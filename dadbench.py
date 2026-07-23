"""DadBench: our trained checkpoint vs off-the-shelf frontier models.

Protocol:
- Identical system prompt, 16 held-out topics x 2 jokes, temperature 0.9.
- OpenRouter models run "as-shipped": NO reasoning params sent; actual
  reasoning-token spend is recorded from usage accounting instead.
- Tinker entrants (base Inkling, r3 checkpoint) run exactly as always evaluated.
- Scoring: validated gates (DQ/known/punchline) + per topic-slot 17-way
  holistic ranking against a canon anchor.

Run: python dadbench.py
"""

import asyncio
import json
import os
import pathlib
import urllib.request

from dotenv import load_dotenv

load_dotenv

import tinker

from common import (
    POLICY_MODEL,
    SYSTEM_PROMPT,
    get_policy_renderer,
    joke_messages,
    make_sampling_params,
    message_text,
)
from grader import JokeGrader, rank_holistic
from topics import CANON_ANCHORS, EVAL_TOPICS

R3_CHECKPOINT = "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final"

OR_MODELS = [
    "openai/gpt-5.6-sol", "openai/gpt-5.6-terra", "openai/gpt-5.6-luna",
    "openai/gpt-5.4-mini",
    "anthropic/claude-fable-5", "anthropic/claude-opus-4.8",
    "anthropic/claude-sonnet-5", "anthropic/claude-haiku-4.5",
    "x-ai/grok-4.5",
    "moonshotai/kimi-k3", "moonshotai/kimi-k2.6",
    "z-ai/glm-5.2",
    "meta/muse-spark-1.1",
    "google/gemini-3.5-flash", "google/gemini-3.1-pro-preview",
]
JOKES_PER_TOPIC = 2
OR_KEY = os.environ["OPENROUTER_API_KEY"]


def _or_call(model: str, topic: str) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Topic: {topic}"},
        ],
        "temperature": 0.9,
        "max_tokens": 6000,
        "usage": {"include": True},
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json"},
    )
    resp = json.load(urllib.request.urlopen(req, timeout=180))
    choice = resp["choices"][0]
    usage = resp.get("usage", {}) or {}
    details = usage.get("completion_tokens_details", {}) or {}
    return {
        "joke": (choice["message"].get("content") or "").strip(),
        "reasoning_tokens": details.get("reasoning_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
    }


async def or_generate(model: str, sem: asyncio.Semaphore) -> list[dict]:
    out = []
    for topic in EVAL_TOPICS:
        for slot in range(JOKES_PER_TOPIC):
            async with sem:
                for attempt in range(3):
                    try:
                        r = await asyncio.to_thread(_or_call, model, topic)
                        break
                    except Exception as e:
                        r = {"joke": "", "reasoning_tokens": 0, "completion_tokens": 0,
                             "error": str(e)[:120]}
                        await asyncio.sleep(3 * (attempt + 1))
            out.append({"model": model, "topic": topic, "slot": slot, **r})
    print(f"  generated: {model}")
    return out


async def tinker_generate(label: str, checkpoint: str | None) -> list[dict]:
    renderer = get_policy_renderer()
    service = tinker.ServiceClient()
    if checkpoint:
        client = await service.create_sampling_client_async(model_path=checkpoint)
    else:
        client = await service.create_sampling_client_async(base_model=POLICY_MODEL)
    params = make_sampling_params(renderer)

    async def one(topic):
        prompt = renderer.build_generation_prompt(joke_messages(topic))
        resp = await client.sample_async(prompt=prompt, num_samples=JOKES_PER_TOPIC,
                                         sampling_params=params)
        rows = []
        for slot, seq in enumerate(resp.sequences):
            message, _ = renderer.parse_response(seq.tokens)
            rows.append({"model": label, "topic": topic, "slot": slot,
                         "joke": message_text(message),
                         "reasoning_tokens": None, "completion_tokens": len(seq.tokens)})
        return rows

    nested = await asyncio.gather(*(one(t) for t in EVAL_TOPICS))
    print(f"  generated: {label}")
    return [r for batch in nested for r in batch]


async def main() -> None:
    print(f"DadBench: {len(OR_MODELS) + 2} contestants x {len(EVAL_TOPICS) * JOKES_PER_TOPIC} jokes")

    cache = pathlib.Path("results/dadbench_gen.json")
    if cache.exists():
        all_rows = json.load(open(cache))
        print(f"loaded {len(all_rows)} cached generations")
    else:
        sem = asyncio.Semaphore(24)
        all_rows = []
        results = await asyncio.gather(
            tinker_generate("OURS:inkling-r3", R3_CHECKPOINT),
            tinker_generate("inkling-base", None),
            *(or_generate(m, sem) for m in OR_MODELS),
        )
        for batch in results:
            all_rows.extend(batch)
        pathlib.Path("results").mkdir(exist_ok=True)
        json.dump(all_rows, open(cache, "w"), indent=2)

    # gates
    grader = JokeGrader()
    gsem = asyncio.Semaphore(16)

    async def gate(row):
        if not row["joke"]:
            row.update({"gate": 0.0, "disqualified": True, "known_joke": False,
                        "punchline_count": 0})
            return
        async with gsem:
            v = await grader.grade(row["topic"], row["joke"])
        row.update({
            "disqualified": v["disqualified"], "known_joke": v["known_joke"],
            "punchline_count": v["punchline_count"],
            "gate": 0.0 if v["disqualified"] else (0.3 if v["known_joke"] else 1.0),
        })

    await asyncio.gather(*(gate(r) for r in all_rows))
    print("gating complete")

    # tournament: per (topic, slot), rank all contestants + canon anchor
    heats = {}
    for r in all_rows:
        heats.setdefault((r["topic"], r["slot"]), []).append(r)

    hsem = asyncio.Semaphore(8)

    async def run_heat(key, rows):
        topic, _ = key
        entrants = [r for r in rows if r["joke"] and not r["disqualified"]
                    and len(r["joke"].split()) <= 80]
        skipped = [r for r in rows if r not in entrants]
        anchor = CANON_ANCHORS[sum(ord(c) for c in topic) % len(CANON_ANCHORS)]
        lineup = [r["joke"] for r in entrants] + [anchor]
        async with hsem:
            ranked = await rank_holistic(grader, lineup)
        if ranked is None:
            for r in rows:
                r["rank_pct"] = None
            return
        m = len(lineup)
        anchor_pos = ranked.index(m - 1)
        for pos, li in enumerate(ranked):
            if li == m - 1:
                continue
            entrants[li]["rank_pct"] = 1 - pos / (m - 1)
            entrants[li]["beat_canon"] = pos < anchor_pos
        for r in skipped:  # DQ'd/empty rank below everyone
            r["rank_pct"] = 0.0
            r["beat_canon"] = False

    await asyncio.gather(*(run_heat(k, v) for k, v in heats.items()))
    print("tournament complete")

    pathlib.Path("results").mkdir(exist_ok=True)
    json.dump(all_rows, open("results/dadbench.json", "w"), indent=2)

    # scoreboard
    def col(model, key, f=lambda x: x):
        vals = [f(r[key]) for r in all_rows if r["model"] == model and r.get(key) is not None]
        return sum(vals) / len(vals) if vals else float("nan")

    models = sorted({r["model"] for r in all_rows},
                    key=lambda m: -col(m, "rank_pct"))
    print(f"\n{'model':<32} {'rank%':>6} {'beatCanon':>9} {'known%':>7} {'DQ%':>5} {'words':>6} {'think_toks':>10}")
    for m in models:
        words = col(m, "joke", lambda j: len(j.split()))
        think = col(m, "reasoning_tokens") if any(
            r["model"] == m and r.get("reasoning_tokens") is not None for r in all_rows) else float("nan")
        print(f"{m:<32} {col(m,'rank_pct'):>6.3f} {col(m,'beat_canon'):>9.2f} "
              f"{col(m,'known_joke'):>6.1%} {col(m,'disqualified'):>4.0%} {words:>6.1f} {think:>10.0f}")


if __name__ == "__main__":
    asyncio.run(main())
