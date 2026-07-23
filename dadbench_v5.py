"""DadBench v5 — the volume run.

Purpose: test whether the v3/v4 standings are stable under
volume, and separate generation variance from judge variance so surprises can
be NAMED (capability vs eval weakness vs style penalty).

Design:
- 3 generations per prompt per model on all 50 prompts (topics 28 had 2 slots,
  +1 new; culture 8 / comparison 8 / context 6 had 1 slot, +2 new).
- Every heat (prompt x slot = 150) judged by BOTH qualified judges TWICE with
  different shuffle seeds -> 600 rankings, uniform protocol.
- Output: results/dadbench_v5_jokes.json (all 1,800 jokes),
  results/dadbench_v5_rankings.json (600 per-heat orderings),
  results/dadbench_v5_summary.json + printed boards with bootstrap CIs.

Run: python dadbench_v5.py
"""

import asyncio
import json
import pathlib
import random
import statistics

from dotenv import load_dotenv

load_dotenv

import tinker

from common import POLICY_MODEL, get_policy_renderer, joke_messages, make_sampling_params, message_text
from dadbench import _or_call
from dadbench_v2 import neutral_rank, FRESH_TOPICS
from topics import CANON_ANCHORS, EVAL_TOPICS

FRONTIER = {
    "gpt-5.6-sol": "openai/gpt-5.6-sol",
    "gpt-5.6-terra": "openai/gpt-5.6-terra",
    "claude-fable-5": "anthropic/claude-fable-5",
    "claude-opus-4.8": "anthropic/claude-opus-4.8",
    "grok-4.5": "x-ai/grok-4.5",
    "kimi-k3": "moonshotai/kimi-k3",
    "glm-5.2": "z-ai/glm-5.2",
    "gemini-3.5-flash": "google/gemini-3.5-flash",
    "gemini-3.1-pro": "google/gemini-3.1-pro-preview",
}
OR2SHORT = {v: k for k, v in FRONTIER.items()}
TINKER_MODELS = {
    "OURS:r4": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "OURS:r5": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "inkling-base": None,
}
ALL_MODELS = list(FRONTIER) + list(TINKER_MODELS)
JUDGES = ["anthropic/claude-sonnet-5", "openai/gpt-5.6-luna"]
JPASSES = 2

CULTURE = ["Tell me a dad joke about Patrick Mahomes", "Tell me a dad joke about Shohei Ohtani",
    "Tell me a dad joke about Beyonce", "Tell me a dad joke about Kendrick Lamar",
    "Tell me a dad joke about Wicked", "Tell me a dad joke about Grogu",
    "Tell me a dad joke about Avatar The Last Airbender", "Tell me a dad joke about Fortnite"]
COMPARISON = ["Tell me a dad joke comparing UI and UX", "Tell me a dad joke comparing Product and Engineering",
    "Tell me a dad joke comparing OpenAI and Anthropic", "Tell me a dad joke comparing GRPO and DPO optimization",
    "Tell me a dad joke comparing Taylor Swift and Beyonce", "Tell me a dad joke comparing Roblox and MineCraft",
    "Tell me a dad joke comparing Beatboxing and Beats in a Box", "Tell me a dad joke comparing Pepsi and Coke"]


def prompts_by_track():
    ctx = json.load(open("context_articles.json"))["articles"]
    out = []
    for t in list(EVAL_TOPICS) + FRESH_TOPICS:
        out.append(("topics", t, t))
    for p in CULTURE:
        out.append(("culture", p, p))
    for p in COMPARISON:
        out.append(("comparison", p, p))
    for a in ctx:
        out.append(("context", a["id"], a["body"]))
    return out  # (track, pid, prompt_text)


def load_existing() -> list[dict]:
    """Normalize v3 (topics, slots 0-1) + v4 (tracks, slot 0) into v5 schema."""
    rows = []
    for r in json.load(open("results/dadbench_v3.json")):
        m = OR2SHORT.get(r["model"], r["model"])
        rows.append({"model": m, "track": "topics", "pid": r["topic"],
                     "slot": r["slot"], "joke": (r.get("joke") or "").strip()})
    for r in json.load(open("results/dadbench_v4.json")):
        rows.append({"model": r["model"], "track": r["track"], "pid": r["pid"],
                     "slot": 0, "joke": (r.get("joke") or "").strip()})
    return rows


def needed_new(existing):
    """Target: slots {0,1,2} everywhere. Return [(model, track, pid, prompt_text, slot)]."""
    have = {(r["model"], r["track"], r["pid"], r["slot"]) for r in existing}
    out = []
    for track, pid, text in prompts_by_track():
        for m in ALL_MODELS:
            for slot in (0, 1, 2):
                if (m, track, pid, slot) not in have:
                    out.append((m, track, pid, text, slot))
    return out


async def generate(existing):
    cache = pathlib.Path("results/dadbench_v5_gen.json")
    if cache.exists():
        return json.load(open(cache))
    todo = needed_new(existing)
    print(f"generating {len(todo)} new jokes", flush=True)

    rows, done = [], 0
    lock = asyncio.Lock()

    async def note(row):
        nonlocal done
        async with lock:
            rows.append(row)
            done += 1
            if done % 50 == 0:
                print(f"  gen {done}/{len(todo)}", flush=True)
                json.dump(rows, open(cache, "w"), indent=1)

    or_sem = asyncio.Semaphore(16)

    async def or_one(m, track, pid, text, slot):
        joke = ""
        for attempt in range(3):
            try:
                async with or_sem:
                    r = await asyncio.to_thread(_or_call, FRONTIER[m], text)
                joke = (r.get("joke") or "").strip()
                if joke:
                    break
            except Exception:
                await asyncio.sleep(3 * (attempt + 1))
        await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": joke})

    # tinker: group by (model, prompt) so one call samples all needed slots
    renderer = get_policy_renderer()
    params = make_sampling_params(renderer)
    service = tinker.ServiceClient()
    tk_clients = {}
    for label, ckpt in TINKER_MODELS.items():
        tk_clients[label] = await (service.create_sampling_client_async(model_path=ckpt) if ckpt
                                   else service.create_sampling_client_async(base_model=POLICY_MODEL))
    tk_sem = asyncio.Semaphore(8)

    async def tk_group(m, track, pid, text, slots):
        try:
            async with tk_sem:
                prompt = renderer.build_generation_prompt(joke_messages(text))
                resp = await tk_clients[m].sample_async(
                    prompt=prompt, num_samples=len(slots), sampling_params=params)
            for slot, seq in zip(slots, resp.sequences):
                joke = message_text(renderer.parse_response(seq.tokens)[0]).strip()
                await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": joke})
        except Exception:
            for slot in slots:
                await note({"model": m, "track": track, "pid": pid, "slot": slot, "joke": ""})

    tasks = []
    tk_groups = {}
    for m, track, pid, text, slot in todo:
        if m in FRONTIER:
            tasks.append(or_one(m, track, pid, text, slot))
        else:
            tk_groups.setdefault((m, track, pid, text), []).append(slot)
    for (m, track, pid, text), slots in tk_groups.items():
        tasks.append(tk_group(m, track, pid, text, sorted(slots)))
    await asyncio.gather(*tasks)
    json.dump(rows, open(cache, "w"), indent=1)
    print(f"generated {len(rows)}", flush=True)
    return rows


async def judge_all(jokes):
    """600 rankings: every heat x 2 judges x 2 passes. Checkpointed."""
    path = pathlib.Path("results/dadbench_v5_rankings.json")
    rankings = json.load(open(path)) if path.exists() else []
    have = {(r["track"], r["pid"], r["slot"], r["judge"], r["pass"]) for r in rankings}

    heats = {}
    for r in jokes:
        r["usable"] = bool(r["joke"]) and len(r["joke"].split()) <= 80
        heats.setdefault((r["track"], r["pid"], r["slot"]), []).append(r)

    sem = asyncio.Semaphore(8)
    lock = asyncio.Lock()
    done = 0
    todo_n = sum(1 for k in heats for j in JUDGES for p in range(JPASSES)
                 if (k[0], k[1], k[2], j.split("/")[-1], p) not in have)
    print(f"judging: {todo_n} rankings to run ({len(heats)} heats)", flush=True)

    async def one(key, hrows, judge, p):
        nonlocal done
        track, pid, slot = key
        jk = judge.split("/")[-1]
        entrants = [r for r in hrows if r["usable"]]
        forfeits = [r["model"] for r in hrows if not r["usable"]]
        anchor = CANON_ANCHORS[sum(ord(c) for c in pid) % len(CANON_ANCHORS)]
        lineup = [r["joke"] for r in entrants] + [anchor]
        seed = hash((pid, slot, judge, p, "v5")) & 0xFFFF
        async with sem:
            ranked = await neutral_rank(judge, lineup, seed)
        row = {"track": track, "pid": pid, "slot": slot, "judge": jk, "pass": p}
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
            if done % 25 == 0:
                print(f"  judged {done}/{todo_n}", flush=True)
                json.dump(rankings, open(path, "w"), indent=1)

    tasks = [one(k, v, j, p) for k, v in heats.items() for j in JUDGES for p in range(JPASSES)
             if (k[0], k[1], k[2], j.split("/")[-1], p) not in have]
    await asyncio.gather(*tasks)
    json.dump(rankings, open(path, "w"), indent=1)
    return rankings


def analyze(jokes, rankings):
    valid = [r for r in rankings if r.get("order")]
    print(f"\nvalid rankings: {len(valid)}/{len(rankings)}", flush=True)

    def heat_scores(r):
        """model -> rank percentile in this heat (forfeits = 0)."""
        n_all = len(r["order"]) + len(r.get("forfeits", []))
        out = {}
        for pos, m in enumerate(r["order"]):
            out[m] = 1 - pos / max(1, n_all - 1)
        for m in r.get("forfeits", []):
            out[m] = 0.0
        return out

    def board(rs, label):
        per_model = {m: [] for m in ALL_MODELS}
        for r in rs:
            for m, s in heat_scores(r).items():
                if m in per_model:
                    per_model[m].append(s)
        # bootstrap CI over ranking-events
        def ci(vals):
            if not vals:
                return (float("nan"),) * 3
            mean = statistics.mean(vals)
            rng = random.Random(7)
            bs = sorted(statistics.mean(rng.choices(vals, k=len(vals))) for _ in range(1000))
            return mean, bs[25], bs[975]
        rows = sorted(((m, *ci(v), len(v)) for m, v in per_model.items()),
                      key=lambda x: -x[1])
        print(f"\n===== {label} =====")
        print(f"{'model':<20} {'mean':>6} {'95% CI':>15} {'n':>5}")
        out = []
        for m, mean, lo, hi, n in rows:
            print(f"{m:<20} {mean:>6.3f} [{lo:>6.3f},{hi:>6.3f}] {n:>5}")
            out.append({"model": m, "mean": round(mean, 4), "lo": round(lo, 4),
                        "hi": round(hi, 4), "n": n})
        return out

    summary = {"overall": board(valid, "OVERALL (all tracks, all passes)")}
    for track in ("topics", "culture", "comparison", "context"):
        summary[track] = board([r for r in valid if r["track"] == track], track.upper())
    for judge in ("claude-sonnet-5", "gpt-5.6-luna"):
        summary[f"judge:{judge}"] = board([r for r in valid if r["judge"] == judge],
                                          f"JUDGE SPLIT — {judge}")

    # judge self-consistency: same heat+judge, pass0 vs pass1 Spearman
    from itertools import combinations
    def spearman(a, b):
        common = [m for m in a if m in b]
        if len(common) < 3:
            return None
        ra = {m: i for i, m in enumerate(a)}
        rb = {m: i for i, m in enumerate(b)}
        xs = [ra[m] for m in common]; ys = [rb[m] for m in common]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
        return num / den if den else None

    by_hj = {}
    for r in valid:
        by_hj.setdefault((r["track"], r["pid"], r["slot"], r["judge"]), {})[r["pass"]] = r["order"]
    self_rhos = [spearman(v[0], v[1]) for v in by_hj.values() if 0 in v and 1 in v]
    self_rhos = [x for x in self_rhos if x is not None]
    by_hp = {}
    for r in valid:
        by_hp.setdefault((r["track"], r["pid"], r["slot"], r["pass"]), {})[r["judge"]] = r["order"]
    cross_rhos = [spearman(list(v.values())[0], list(v.values())[1])
                  for v in by_hp.values() if len(v) == 2]
    cross_rhos = [x for x in cross_rhos if x is not None]
    summary["judge_self_consistency_mean_rho"] = round(statistics.mean(self_rhos), 3)
    summary["inter_judge_mean_rho"] = round(statistics.mean(cross_rhos), 3)
    print(f"\njudge self-consistency (same judge, re-shuffled re-ask): mean ρ = {summary['judge_self_consistency_mean_rho']} (n={len(self_rhos)})")
    print(f"inter-judge agreement (Sonnet vs Luna, same heat+pass):   mean ρ = {summary['inter_judge_mean_rho']} (n={len(cross_rhos)})")

    # style: within-heat rank vs word count
    pairs = []
    wc = {}
    for j in jokes:
        wc[(j["track"], j["pid"], j["slot"], j["model"])] = len(j["joke"].split()) if j["joke"] else 0
    for r in valid:
        n_all = len(r["order"])
        for pos, m in enumerate(r["order"]):
            w = wc.get((r["track"], r["pid"], r["slot"], m))
            if w:
                pairs.append((w, 1 - pos / max(1, n_all - 1)))
    mx = statistics.mean(p[0] for p in pairs); my = statistics.mean(p[1] for p in pairs)
    num = sum((x - mx) * (y - my) for x, y in pairs)
    den = (sum((x - mx) ** 2 for x, _ in pairs) * sum((y - my) ** 2 for _, y in pairs)) ** 0.5
    summary["wordcount_rank_r"] = round(num / den, 3)
    print(f"word count vs within-heat rank percentile: r = {summary['wordcount_rank_r']} (n={len(pairs)})")

    json.dump(summary, open("results/dadbench_v5_summary.json", "w"), indent=1)
    print("\nwrote results/dadbench_v5_summary.json", flush=True)


async def main():
    existing = load_existing()
    new = await generate(existing)
    jokes = existing + new
    json.dump(jokes, open("results/dadbench_v5_jokes.json", "w"), indent=1)
    print(f"total jokes: {len(jokes)}", flush=True)
    rankings = await judge_all(jokes)
    analyze(jokes, rankings)


if __name__ == "__main__":
    asyncio.run(main())
