"""DadBench P6 — Run 3. The re-calibrated tournament.

vs Run 2 (v5): fresh generations on the SAME 50 prompts (longitudinal);
all-neutral 3-judge panel seated by exam (muse-spark-1.1, mimo-v2.5,
nemotron-3-ultra — zero family overlap with contestants); qualification
wording; fame column; dimensional panel (display-only). 900 rankings.

Run: python dadbench_p6.py
"""

import asyncio
import json
import os
import pathlib
import random
import statistics
import urllib.request

from dotenv import load_dotenv

load_dotenv

import tinker

import dadbench_v2
from common import POLICY_MODEL, get_policy_renderer, joke_messages, make_sampling_params, message_text
from dadbench import _or_call
from dadbench_v2 import neutral_rank
from dadbench_v5 import FRONTIER, TINKER_MODELS, ALL_MODELS, prompts_by_track
from topics import CANON_ANCHORS
from train_rl import canon_fame

# Gate-2 decision: judges get the question they were validated on.
dadbench_v2.NEUTRAL_PROMPT = """Here are {n} dad jokes. Rank them from best to worst on ONE question:
which would a real dad be proudest to inflict on his family?

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""

OR_KEY = os.environ["OPENROUTER_API_KEY"]
PANEL_PATTERNS = {"muse-spark-1.1": ["muse-spark"], "mimo-v2.5": ["mimo-v2.5", "mimo"],
                  "nemotron-3-ultra": ["nemotron-3-ultra"]}

# P6 fix: v1–v5 sent NO reasoning param, so every frontier
# model ran whatever OUR pipe's OpenRouter defaults happened to be — Gemini
# averaged ~16K thinking tokens/joke while Sol got ~1K. Budget-matched now:
# uniform reasoning cap, and ACTUAL usage logged per joke (verify, don't assume).
REASONING_CAP = 2048

from common import SYSTEM_PROMPT

def _or_call_matched(model: str, topic: str) -> dict:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Topic: {topic}"},
        ],
        "temperature": 0.9,
        "max_tokens": 6000,
        "usage": {"include": True},
    }
    # Calibrated parity (probe-verified 2026-07-20): the unified reasoning param
    # SUPPRESSES Kimi's thinking (~1.25K native -> ~8 tokens) instead of capping
    # it, and native Kimi sits in-band anyway. Everyone else gets the ceiling.
    if "kimi" not in model:
        payload["reasoning"] = {"max_tokens": REASONING_CAP}
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json"},
    )
    resp = json.load(urllib.request.urlopen(req, timeout=180))
    choice = resp["choices"][0]
    usage = resp.get("usage", {}) or {}
    details = usage.get("completion_tokens_details", {}) or {}
    return {"joke": (choice["message"].get("content") or "").strip(),
            "reasoning_tokens": details.get("reasoning_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0)}

def resolve_judges():
    req = urllib.request.Request("https://openrouter.ai/api/v1/models",
                                 headers={"Authorization": f"Bearer {OR_KEY}"})
    ids = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=30))["data"]]
    out = {}
    for name, pats in PANEL_PATTERNS.items():
        for p in pats:
            hits = [i for i in ids if p in i and ":free" not in i] or [i for i in ids if p in i]
            if hits:
                out[name] = hits[0]
                break
    assert len(out) == 3, out
    return out

JPASSES = 2


async def generate():
    cache = pathlib.Path("results/dadbench_p6_gen_matched.json")
    if cache.exists():
        return json.load(open(cache))
    prompts = prompts_by_track()
    rows, done = [], 0
    lock = asyncio.Lock()
    total = len(prompts) * len(ALL_MODELS) * 3

    async def note(row):
        nonlocal done
        async with lock:
            rows.append(row)
            done += 1
            if done % 100 == 0:
                print(f"  gen {done}/{total}", flush=True)
                json.dump(rows, open(cache, "w"), indent=1)

    or_sem = asyncio.Semaphore(16)

    async def or_one(m, track, pid, text, slot):
        joke, rt, ct = "", 0, 0
        for attempt in range(3):
            try:
                async with or_sem:
                    r = await asyncio.to_thread(_or_call_matched, FRONTIER[m], text)
                joke, rt, ct = (r.get("joke") or "").strip(), r.get("reasoning_tokens", 0), r.get("completion_tokens", 0)
                if joke:
                    break
            except Exception:
                await asyncio.sleep(3 * (attempt + 1))
        await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": joke,
                    "reasoning_tokens": rt, "completion_tokens": ct})

    renderer = get_policy_renderer()
    params = make_sampling_params(renderer)
    service = tinker.ServiceClient()
    tk_clients = {}
    for label, ckpt in TINKER_MODELS.items():
        tk_clients[label] = await (service.create_sampling_client_async(model_path=ckpt) if ckpt
                                   else service.create_sampling_client_async(base_model=POLICY_MODEL))
    tk_sem = asyncio.Semaphore(8)

    async def tk_group(m, track, pid, text):
        try:
            async with tk_sem:
                prompt = renderer.build_generation_prompt(joke_messages(text))
                resp = await tk_clients[m].sample_async(prompt=prompt, num_samples=3,
                                                        sampling_params=params)
            for slot, seq in enumerate(resp.sequences):
                joke = message_text(renderer.parse_response(seq.tokens)[0]).strip()
                await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": joke})
        except Exception:
            for slot in range(3):
                await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": ""})

    tasks = []
    for track, pid, text in prompts:
        for m in FRONTIER:
            for slot in range(3):
                tasks.append(or_one(m, track, pid, text, slot))
        for m in TINKER_MODELS:
            tasks.append(tk_group(m, track, pid, text))
    await asyncio.gather(*tasks)
    json.dump(rows, open(cache, "w"), indent=1)
    print(f"generated {len(rows)}", flush=True)
    return rows


async def judge_all(jokes, judges):
    path = pathlib.Path("results/dadbench_p6_rankings.json")
    rankings = json.load(open(path)) if path.exists() else []
    have = {(r["track"], r["pid"], r["slot"], r["judge"], r["pass"]) for r in rankings}
    heats = {}
    for r in jokes:
        r["usable"] = bool(r["joke"]) and len(r["joke"].split()) <= 80
        heats.setdefault((r["track"], r["pid"], r["slot"]), []).append(r)
    sem = asyncio.Semaphore(9)
    lock = asyncio.Lock()
    done = 0
    todo = [(k, v, jn, jm, p) for k, v in heats.items() for jn, jm in judges.items()
            for p in range(JPASSES) if (k[0], k[1], k[2], jn, p) not in have]
    print(f"judging: {len(todo)} rankings ({len(heats)} heats x 3 judges x 2 passes)", flush=True)

    async def one(key, hrows, jname, jmodel, p):
        nonlocal done
        track, pid, slot = key
        entrants = [r for r in hrows if r["usable"]]
        forfeits = [r["model"] for r in hrows if not r["usable"]]
        anchor = CANON_ANCHORS[sum(ord(c) for c in pid) % len(CANON_ANCHORS)]
        lineup = [r["joke"] for r in entrants] + [anchor]
        seed = hash((pid, slot, jname, p, "p6")) & 0xFFFF
        async with sem:
            ranked = await neutral_rank(jmodel, lineup, seed)
        row = {"track": track, "pid": pid, "slot": slot, "judge": jname, "pass": p}
        if ranked is None:
            row["order"] = None
        else:
            m = len(lineup)
            row["anchor_pos"] = ranked.index(m - 1)
            row["order"] = [entrants[li]["model"] for li in ranked if li != m - 1]
            row["forfeits"] = forfeits
        async with lock:
            rankings.append(row)
            done += 1
            if done % 50 == 0:
                print(f"  judged {done}/{len(todo)}", flush=True)
                json.dump(rankings, open(path, "w"), indent=1)

    await asyncio.gather(*(one(*t) for t in todo))
    json.dump(rankings, open(path, "w"), indent=1)
    return rankings


def analyze(jokes, rankings, judges):
    valid = [r for r in rankings if r.get("order")]
    print(f"\nvalid rankings: {len(valid)}/{len(rankings)}", flush=True)
    per_judge_valid = {}
    for jn in judges:
        js = [r for r in rankings if r["judge"] == jn]
        per_judge_valid[jn] = sum(1 for r in js if r.get("order")) / max(1, len(js))
    print("parse rate per judge:", {k: round(v, 3) for k, v in per_judge_valid.items()})

    def heat_scores(r):
        n_all = len(r["order"]) + len(r.get("forfeits", []))
        out = {}
        for pos, m in enumerate(r["order"]):
            out[m] = 1 - pos / max(1, n_all - 1)
        for m in r.get("forfeits", []):
            out[m] = 0.0
        return out

    def board(rs, label):
        per = {m: [] for m in ALL_MODELS}
        for r in rs:
            for m, s in heat_scores(r).items():
                if m in per:
                    per[m].append(s)
        def ci(vals):
            if not vals:
                return (float("nan"),) * 3
            mean = statistics.mean(vals)
            rng = random.Random(7)
            bs = sorted(statistics.mean(rng.choices(vals, k=len(vals))) for _ in range(1000))
            return mean, bs[25], bs[975]
        rows = sorted(((m, *ci(v), len(v)) for m, v in per.items()), key=lambda x: -x[1])
        print(f"\n===== {label} =====")
        print(f"{'model':<20} {'mean':>6} {'95% CI':>17} {'n':>5}")
        out = []
        for m, mean, lo, hi, n in rows:
            print(f"{m:<20} {mean:>6.3f} [{lo:>6.3f},{hi:>7.3f}] {n:>5}")
            out.append({"model": m, "mean": round(mean, 4), "lo": round(lo, 4),
                        "hi": round(hi, 4), "n": n})
        return out

    summary = {"overall": board(valid, "P6 OVERALL")}
    for track in ("topics", "culture", "comparison", "context"):
        summary[track] = board([r for r in valid if r["track"] == track], f"P6 {track.upper()}")
    for jn in judges:
        summary[f"judge:{jn}"] = board([r for r in valid if r["judge"] == jn], f"JUDGE — {jn}")

    # fame + style columns
    stats = {m: {"n": 0, "f2": 0, "words": [], "qa": 0} for m in ALL_MODELS}
    for j in jokes:
        if not j["joke"]:
            continue
        s = stats[j["model"]]
        s["n"] += 1
        s["f2"] += canon_fame(j["joke"]) >= 2
        s["words"].append(len(j["joke"].split()))
        s["qa"] += "?" in j["joke"]
    rtok = {m: [] for m in ALL_MODELS}
    for j in jokes:
        if j.get("reasoning_tokens"):
            rtok[j["model"]].append(j["reasoning_tokens"])
    print(f"\n{'model':<20}{'fame>=2%':>9}{'words':>7}{'QA%':>6}{'think-tok':>10}")
    summary["style"] = {}
    for m in ALL_MODELS:
        s = stats[m]
        if not s["n"]:
            continue
        tk = round(statistics.mean(rtok[m])) if rtok[m] else (1100 if m in TINKER_MODELS else 0)
        row = {"fame2": round(s["f2"] / s["n"], 4), "words": round(statistics.mean(s["words"]), 1),
               "qa": round(s["qa"] / s["n"], 3), "think_tokens": tk}
        summary["style"][m] = row
        print(f"{m:<20}{row['fame2']:>9.1%}{row['words']:>7.1f}{row['qa']:>6.0%}{tk:>10}")

    # judge consistency
    def spearman(a, b):
        common = [m for m in a if m in b]
        if len(common) < 3:
            return None
        ra = {m: i for i, m in enumerate(a)}
        rb = {m: i for i, m in enumerate(b)}
        xs = [ra[m] for m in common]
        ys = [rb[m] for m in common]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
        return num / den if den else None

    by_hj = {}
    for r in valid:
        by_hj.setdefault((r["track"], r["pid"], r["slot"], r["judge"]), {})[r["pass"]] = r["order"]
    selfr = [spearman(v[0], v[1]) for v in by_hj.values() if 0 in v and 1 in v]
    selfr = [x for x in selfr if x is not None]
    by_hp = {}
    for r in valid:
        by_hp.setdefault((r["track"], r["pid"], r["slot"], r["pass"]), {})[r["judge"]] = r["order"]
    cross = []
    for v in by_hp.values():
        ks = list(v)
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                x = spearman(v[ks[i]], v[ks[j]])
                if x is not None:
                    cross.append(x)
    summary["judge_self_rho"] = round(statistics.mean(selfr), 3) if selfr else None
    summary["inter_judge_rho"] = round(statistics.mean(cross), 3) if cross else None
    print(f"\njudge self-consistency ρ={summary['judge_self_rho']}  inter-judge ρ={summary['inter_judge_rho']}")

    # longitudinal vs v5
    try:
        v5 = json.load(open("results/dadbench_v5_summary.json"))
        old = {r["model"]: r["mean"] for r in v5["overall"]}
        new = {r["model"]: r["mean"] for r in summary["overall"]}
        print(f"\n===== LONGITUDINAL: P6 vs Run 2 =====")
        print(f"{'model':<20}{'run2':>7}{'P6':>7}{'delta':>8}")
        for m in sorted(new, key=lambda m: -new[m]):
            if m in old:
                print(f"{m:<20}{old[m]:>7.3f}{new[m]:>7.3f}{new[m]-old[m]:>+8.3f}")
    except Exception as e:
        print("longitudinal compare failed:", e)

    json.dump(summary, open("results/dadbench_p6_summary.json", "w"), indent=1)
    print("\nwrote results/dadbench_p6_summary.json", flush=True)


async def main():
    judges = resolve_judges()
    print("panel:", judges, flush=True)
    jokes = await generate()
    print(f"total jokes: {len(jokes)}", flush=True)
    rankings = await judge_all(jokes, judges)
    analyze(jokes, rankings, judges)


if __name__ == "__main__":
    asyncio.run(main())
