"""DadBench public arena API — live joke generation with guardrails.

Serves POST /round: takes a visitor topic, generates 6 blind jokes in parallel
(our two Tinker LoRA checkpoints + 4 frontier models via OpenRouter), logs the
round to Supabase, and returns shuffled entrants. Votes are inserted directly
from the client into Supabase (anon, RLS insert-only); this service only guards
the expensive path: generation.

Guardrails:
  - topic 3..4000 chars, control chars stripped, small blocklist
  - per-session cap (default 6 live rounds) and global daily cap (default 150),
    both counted from the Supabase live-rounds log
  - per-model timeouts; a model that produces nothing is a forfeit, never an error
"""

import asyncio
import datetime
import os
import random
import re
import uuid

import httpx
import tinker
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from tml_renderers import chat, tokenizers, v0
from tml_renderers.tinker import token_spans_to_tinker_model_input

SYSTEM_PROMPT = (
    "You are a master of dad jokes. When given a topic, reply with exactly one "
    "dad joke about that topic. The joke must be ORIGINAL — invented by you, "
    "not a well-known existing joke. No preamble, no explanation."
)

OURS = {
    # Arena roster per 2026-07-20 decision: R5 (flagship) + R6 (the
    # reader's-objection reward, statistically tied with R5 under both
    # instruments). R4 retired from the arena; it remains in historical
    # tournament boards only.
    # Tinker sampler-weights paths for the two shipped checkpoints (set in the environment)
    "OURS:R6": os.environ.get("OURS_R6_WEIGHTS", ""),
    "OURS:r5": os.environ.get("OURS_R5_WEIGHTS", ""),
}
FRONTIER = {
    # Full benchmark roster (2026-07-23): every model from the P7 field competes live.
    "claude-fable-5": "anthropic/claude-fable-5",
    "claude-opus-4.8": "anthropic/claude-opus-4.8",
    "gpt-5.6-sol": "openai/gpt-5.6-sol",
    "gpt-5.6-terra": "openai/gpt-5.6-terra",
    "gemini-3.1-pro": "google/gemini-3.1-pro-preview",
    "gemini-3.5-flash": "google/gemini-3.5-flash",
    "grok-4.5": "x-ai/grok-4.5",
    "glm-5.2": "z-ai/glm-5.2",
    "muse-spark-1.1": "meta/muse-spark-1.1",
    "kimi-k3": "moonshotai/kimi-k3",
}

# A live round pins our flagship and rotates the rest, so it stays ~6-wide (fast,
# bounded cost) while the full roster appears over many rounds.
PINNED = "OURS:R6"
SHOWN = int(os.environ.get("ROUND_SHOWN", "6"))

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
# Prefer the service-role key (bypasses RLS) so anon INSERT can be revoked on the
# tables; falls back to the anon key if the service-role var isn't set (safe default).
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ["SUPABASE_ANON_KEY"]
OR_KEY = os.environ["OPENROUTER_API_KEY"]
SESSION_CAP = int(os.environ.get("SESSION_CAP", "6"))
DAILY_CAP = int(os.environ.get("DAILY_CAP", "150"))
# Per-IP daily ceiling so no single visitor can drain the global DAILY_CAP budget.
IP_DAILY_CAP = int(os.environ.get("IP_DAILY_CAP", "20"))
TINKER_TIMEOUT = float(os.environ.get("TINKER_TIMEOUT", "90"))
OR_TIMEOUT = float(os.environ.get("OR_TIMEOUT", "75"))
# Optional Slack Incoming Webhook. Unset = notifications silently disabled.
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")
# Keep the Tinker samplers hot so the pinned model never cold-starts (60-95s) mid-round.
# Warms at startup, then re-pings every KEEPWARM_SEC (0 disables).
KEEPWARM_SEC = int(os.environ.get("KEEPWARM_SEC", "180"))

BLOCKLIST = re.compile(
    r"\b(nigg|faggot|kike|spic\b|chink|tranny|rape|beheading)", re.IGNORECASE
)

app = FastAPI(title="dadbench-arena")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https://(www\.)?aimatey\.co|https://.*\.vercel\.app|http://localhost(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)

_tok = tokenizers.o200k_base_chat()
_rend = v0.Renderer(_tok)
_tinker_clients: dict[str, object] = {}
_ip_hits: dict[str, list[float]] = {}
_ip_day: dict[str, tuple[str, int]] = {}  # ip -> (utc_date, accepted count today)
_slack_last: dict[str, float] = {}  # throttle key -> last-sent loop time
_bg_tasks: set = set()  # keep fire-and-forget tasks referenced until they finish
_last_used: dict[str, float] = {}  # label -> loop time of last successful sample (for idle keep-warm)


def fire(coro) -> None:
    """Schedule a coroutine without awaiting it; never lets it block a response."""
    t = asyncio.get_event_loop().create_task(coro)
    _bg_tasks.add(t)
    t.add_done_callback(_bg_tasks.discard)


def slack_throttled(key: str, seconds: float) -> bool:
    """True if a ping for `key` was already sent within `seconds` (suppress it)."""
    now = asyncio.get_event_loop().time()
    if now - _slack_last.get(key, 0.0) < seconds:
        return True
    _slack_last[key] = now
    return False


async def notify_slack(text: str) -> None:
    """Fire-and-forget Slack ping. No-op if unconfigured; never raises into a request."""
    if not SLACK_WEBHOOK_URL:
        return
    try:
        async with httpx.AsyncClient() as http:
            await http.post(SLACK_WEBHOOK_URL, json={"text": text}, timeout=8)
    except Exception:
        pass


def build_prompt(topic: str):
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Topic: {topic}"},
    ]
    oai = chat.OpenAIMessage.from_oss_messages(msgs)
    native = []
    for m in oai:
        native.extend(m.to_messages())
    spans, parser = _rend.render_for_completion_with_effort(native, 0.9)
    return token_spans_to_tinker_model_input(spans), parser


async def get_tinker_client(label: str):
    if label not in _tinker_clients:
        # pyqwest (rust transport) can't connect from this container; the SDK's
        # httpx fallback is a supported server flag and works. JWT auth stays on.
        svc = tinker.ServiceClient(
            _client_config={"pjwt_auth_enabled": True, "use_pyqwest_transport": False}
        )
        _tinker_clients[label] = await svc.create_sampling_client_async(
            model_path=OURS[label]
        )
    return _tinker_clients[label]


async def sample_ours(label: str, topic: str) -> str:
    client = await get_tinker_client(label)
    mi, parser = build_prompt(topic)
    resp = await client.sample_async(
        prompt=mi,
        num_samples=1,
        sampling_params=tinker.SamplingParams(
            max_tokens=1100, temperature=0.9, stop=[200006]
        ),
    )
    msgs = parser.parse_tokens(list(resp.sequences[0].tokens)) or []
    texts = [
        c.text
        for m in msgs
        for c in ([m.content] if not isinstance(m.content, (list, tuple)) else m.content)
        if isinstance(c, chat.Text)
    ]
    return "\n".join(texts).strip()


async def sample_frontier(or_model: str, topic: str, http: httpx.AsyncClient) -> str:
    r = await http.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {OR_KEY}"},
        json={
            "model": or_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Topic: {topic}"},
            ],
            "temperature": 0.9,
            "max_tokens": 6000,
            # Cap thinking so heavy reasoners (GPT/Opus) answer inside the live
            # timeout instead of forfeiting — and everyone runs at a matched,
            # modest effort, which is the arena's whole compute-parity point.
            # Ignored by models without a reasoning stage.
            "reasoning": {"effort": "low"},
        },
        timeout=OR_TIMEOUT,
    )
    r.raise_for_status()
    return (r.json()["choices"][0]["message"].get("content") or "").strip()


async def sb(http: httpx.AsyncClient, method: str, path: str, **kw):
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        **kw.pop("headers", {}),
    }
    return await http.request(
        method, f"{SUPABASE_URL}/rest/v1/{path}", headers=headers, timeout=15, **kw
    )


async def count_rows(http, table: str, filters: str) -> int:
    r = await sb(
        http, "HEAD", f"{table}?select=id&{filters}",
        headers={"Prefer": "count=exact"},
    )
    cr = r.headers.get("content-range", "*/0")
    try:
        return int(cr.split("/")[-1])
    except ValueError:
        return 0


class RoundReq(BaseModel):
    topic: str
    session_id: str


@app.get("/health")
async def health():
    return {"ok": True, "contestants": list(OURS) + list(FRONTIER)}


async def _warm_one(label: str) -> None:
    """Sample once to load/keep the Tinker checkpoint hot (first call loads the 975B model)."""
    try:
        t0 = asyncio.get_event_loop().time()
        await sample_ours(label, "a warm up topic")
        _last_used[label] = asyncio.get_event_loop().time()
        print(f"[warmup] {label} ready {_last_used[label] - t0:.1f}s", flush=True)
    except Exception as e:
        print(f"[warmup] {label} failed: {type(e).__name__}: {str(e)[:120]}", flush=True)


async def _keepwarm_loop() -> None:
    """Idle-only: ping a checkpoint only if no real round (or ping) has exercised it
    within KEEPWARM_SEC. During live traffic the pinned R6 stays hot for free."""
    while True:
        await asyncio.sleep(min(KEEPWARM_SEC, 45))
        now = asyncio.get_event_loop().time()
        for lb in OURS:
            if now - _last_used.get(lb, 0.0) >= KEEPWARM_SEC:
                fire(_warm_one(lb))


@app.on_event("startup")
async def _startup_warm() -> None:
    for lb in OURS:
        fire(_warm_one(lb))
    if KEEPWARM_SEC > 0:
        fire(_keepwarm_loop())


_pending: dict[str, int] = {}  # session -> in-flight generations


async def _generate_round(round_id: str, topic: str, session: str) -> None:
    """Background generation. The result lands as a Supabase row the client
    polls for — a dropped client connection can no longer lose the round."""
    try:
        async with httpx.AsyncClient() as http:

            async def guarded(label, coro):
                t0 = asyncio.get_event_loop().time()
                try:
                    timeout = TINKER_TIMEOUT if label in OURS else OR_TIMEOUT
                    joke = await asyncio.wait_for(coro, timeout=timeout + 5)
                    dt = asyncio.get_event_loop().time() - t0
                    if joke and len(joke.split()) <= 120:
                        _last_used[label] = t0 + dt
                        print(f"[gen] {label}: ok {dt:.1f}s {len(joke.split())}w", flush=True)
                        return label, joke
                    print(f"[gen] {label}: DROP {dt:.1f}s {'empty' if not joke else str(len(joke.split()))+'w_too_long'}", flush=True)
                except Exception as e:
                    dt = asyncio.get_event_loop().time() - t0
                    print(f"[gen] {label}: FAIL {dt:.1f}s {type(e).__name__}: {str(e)[:150]}", flush=True)
                return label, ""

            # pin the flagship, rotate 5 of the rest -> SHOWN-wide round
            others = [lb for lb in list(OURS) + list(FRONTIER) if lb != PINNED]
            roster = [PINNED] + random.sample(others, min(SHOWN - 1, len(others)))
            tasks = [
                guarded(lb, sample_ours(lb, topic) if lb in OURS
                        else sample_frontier(FRONTIER[lb], topic, http))
                for lb in roster
            ]
            results = await asyncio.gather(*tasks)
            entrants = [{"model": lb, "joke": j} for lb, j in results if j]
            random.shuffle(entrants)
            payload = {
                "entrants": entrants,
                "forfeits": [lb for lb, j in results if not j],
            }
            await sb(
                http, "POST", "dadbench_live_rounds",
                json={"id": round_id, "session_id": session, "topic": topic,
                      "jokes": payload},
                headers={"Prefer": "return=minimal"},
            )
    except Exception:
        # Best-effort failure marker so the client gets a clear error, not a timeout.
        try:
            async with httpx.AsyncClient() as http:
                await sb(
                    http, "POST", "dadbench_live_rounds",
                    json={"id": round_id, "session_id": session, "topic": topic,
                          "jokes": {"entrants": [], "forfeits": []}},
                    headers={"Prefer": "return=minimal"},
                )
        except Exception:
            pass
    finally:
        _pending[session] = max(0, _pending.get(session, 1) - 1)


@app.post("/round")
async def round_(req: RoundReq, request: Request):
    topic = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", req.topic).strip()
    session = req.session_id.strip()
    if not (3 <= len(topic) <= 4000):
        raise HTTPException(422, "Topic must be 3–4000 characters.")
    if not (8 <= len(session) <= 64) or not re.fullmatch(r"[A-Za-z0-9_-]+", session):
        raise HTTPException(422, "Bad session id.")
    if BLOCKLIST.search(topic):
        raise HTTPException(422, "Keep it wholesome — this is a dad-joke arena.")

    now = asyncio.get_event_loop().time()
    # Railway terminates TLS at a proxy, so request.client.host is the proxy, not the
    # visitor. Use the left-most X-Forwarded-For hop (the real client) when present.
    xff = request.headers.get("x-forwarded-for", "")
    ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "?")
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()

    # per-IP burst limit: 4 rounds / 10 min (in-memory)
    hits = [t for t in _ip_hits.get(ip, []) if now - t < 600]
    if len(hits) >= 4:
        if not slack_throttled(f"burst:{ip}", 900):
            fire(notify_slack(f"⏳ DadBench arena — `{ip}` hit the burst limit (4 rounds / 10 min)."))
        raise HTTPException(429, "Easy there, sport. Try again in a few minutes.")

    # per-IP daily cap (in-memory): one visitor can't drain the global budget
    d_day, d_cnt = _ip_day.get(ip, (today, 0))
    if d_day != today:
        d_cnt = 0
    if d_cnt >= IP_DAILY_CAP:
        if not slack_throttled(f"ipday:{ip}", 3600):
            fire(notify_slack(
                f"🚧 DadBench arena — `{ip}` hit the per-IP daily cap ({IP_DAILY_CAP}). Global budget protected."
            ))
        raise HTTPException(429, "You've hit today's per-visitor limit. The banked arena is still bottomless!")

    async with httpx.AsyncClient() as http:
        done = await count_rows(http, "dadbench_live_rounds", f"session_id=eq.{session}")
        if done + _pending.get(session, 0) >= SESSION_CAP:
            raise HTTPException(
                429,
                f"You've used your {SESSION_CAP} live rounds — the banked arena is bottomless though.",
            )
        day_total = await count_rows(http, "dadbench_live_rounds", f"created_at=gte.{today}") + sum(_pending.values())
        if day_total >= DAILY_CAP:
            if not slack_throttled("globalday", 1800):
                fire(notify_slack(
                    f"🛑 DadBench arena — global daily generation budget hit ({DAILY_CAP}/day). "
                    "Live rounds paused for the day; banked arena still serving. Spend is capped."
                ))
            raise HTTPException(
                429, "The arena hit today's global generation budget. Banked rounds still work!"
            )

    # accepted — count it against both in-memory per-IP ceilings
    _ip_hits[ip] = hits + [now]
    _ip_day[ip] = (today, d_cnt + 1)

    round_id = str(uuid.uuid4())
    _pending[session] = _pending.get(session, 0) + 1
    asyncio.get_event_loop().create_task(_generate_round(round_id, topic, session))
    return {"round_id": round_id, "pending": True}
