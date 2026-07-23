"""P7 judge exam — the reasoning-parity re-exam.

The P6 exam sent NO reasoning param, so every candidate judged under its
OpenRouter default: Muse thought ~59x more than nemotron. This re-exam runs
every candidate under a uniform reasoning ceiling (2048, same as generation
parity) plus targeted variants the author requested, and logs actual tokens/call
so the cost-validity frontier is measurable, not vibes.

Method (identical for every candidate, so rows are comparable WITHIN this
exam): 3 passes x groups of 8 over the 101-joke ledger, validated wording,
normalized position -> mean score -> Spearman vs the author's ratings
(overall / ours / frontier / canon splits).

Run: .venv/bin/python judge_exam_p7.py
"""
import asyncio
import collections
import json
import random
import statistics
import urllib.request

from dotenv import load_dotenv

load_dotenv
import os

OR_KEY = os.environ["OPENROUTER_API_KEY"]

PROMPT = """Here are {n} dad jokes. Rank them from best to worst on ONE question:
which would a real dad be proudest to inflict on his family?

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""

CAP = {"max_tokens": 2048}
CANDIDATES = {
    # incumbents, re-examined under parity (muse-default = old condition anchor)
    "muse-default":       ("meta/muse-spark-1.1", None),
    "muse-cap2048":       ("meta/muse-spark-1.1", CAP),
    "mimo-cap2048":       ("xiaomi/mimo-v2.5-pro", CAP),
    "nemotron-cap2048":   ("nvidia/nemotron-3-ultra-550b-a55b", CAP),
    # the author's candidate list (2026-07-20)
    "gemma-4-31b":        ("google/gemma-4-31b-it", None),
    "deepseek-flash-high": ("deepseek/deepseek-v4-flash", {"effort": "high"}),
    "deepseek-pro-cap":   ("deepseek/deepseek-v4-pro", CAP),
    "minimax-m3-cap":     ("minimax/minimax-m3", CAP),
    "qwen3.7-plus-cap":   ("qwen/qwen3.7-plus", CAP),
}
PASSES = 3
GROUP = 8


def _call(model: str, prompt: str, reasoning) -> dict:
    payload = {"model": model, "temperature": 0.0, "max_tokens": 8000,
               "messages": [{"role": "user", "content": prompt}],
               "usage": {"include": True}}
    if reasoning:
        payload["reasoning"] = reasoning
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json"})
    resp = json.load(urllib.request.urlopen(req, timeout=240))
    usage = resp.get("usage", {}) or {}
    return {"text": resp["choices"][0]["message"].get("content") or "",
            "tokens": usage.get("completion_tokens", 0),
            "cost": usage.get("cost", 0.0)}


async def rank_group(model, reasoning, jokes, seed):
    order = list(range(len(jokes)))
    random.Random(seed).shuffle(order)
    numbered = "\n".join(f"{i + 1}. {jokes[order[i]]}" for i in range(len(order)))
    prompt = PROMPT.format(n=len(jokes), jokes=numbered)
    for attempt, rz in enumerate((reasoning, reasoning, None)):
        try:
            r = await asyncio.to_thread(_call, model, prompt, rz)
            raw = r["text"]
            end = raw.rfind("}")
            start = raw.rfind("{", 0, end)
            idxs = [int(x) - 1 for x in json.loads(raw[start:end + 1])["ranking"]]
            if sorted(idxs) == list(range(len(jokes))):
                return [order[i] for i in idxs], r["tokens"], r["cost"]
        except Exception:
            continue
    return None, 0, 0.0


def spearman(xs, ys):
    def ranks(v):
        s = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and v[s[j + 1]] == v[s[i]]:
                j += 1
            for k in range(i, j + 1):
                r[s[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


OURS_SRC = {"round1", "round2", "round3", "round4", "round5", "r5", "R6",
            "OURS:r4", "OURS:r5", "baseline"}


async def main():
    led = json.load(open)
    agg = collections.defaultdict(list)
    cls = {}
    for r in led:
        agg[r["joke"]].append(r["rating"])
        src = r["source"]
        cls[r["joke"]] = ("ours" if src in OURS_SRC else
                          "canon" if src.lower() == "canon" else "frontier")
    jokes = sorted(agg)
    truth = {j: statistics.mean(v) for j, v in agg.items()}
    print(f"{len(jokes)} unique jokes; splits:",
          collections.Counter(cls.values()), flush=True)

    sem = asyncio.Semaphore(10)
    out = {}

    async def exam(name, model, reasoning):
        pos = collections.defaultdict(list)   # joke -> normalized positions
        toks, costs, fails = [], [], 0
        tasks = []
        for p in range(PASSES):
            idx = list(range(len(jokes)))
            random.Random(1000 + p).shuffle(idx)
            groups = [idx[i:i + GROUP] for i in range(0, len(idx), GROUP)]
            if len(groups[-1]) < 5:
                groups[-2].extend(groups.pop())
            for gi, g in enumerate(groups):
                tasks.append((p, gi, g))

        async def one(p, gi, g):
            nonlocal fails
            async with sem:
                ranked, t, c = await rank_group(
                    model, reasoning, [jokes[i] for i in g], hash((name, p, gi)) & 0xFFFF)
            if ranked is None:
                fails += 1
                return
            toks.append(t)
            costs.append(c)
            n = len(g)
            for posn, local in enumerate(ranked):
                pos[g[local]].append(1 - posn / (n - 1))

        await asyncio.gather(*(one(*t) for t in tasks))
        scored = {jokes[i]: statistics.mean(v) for i, v in pos.items() if v}
        keys = [j for j in jokes if j in scored]
        row = {"model": model, "reasoning": reasoning, "n": len(keys),
               "fails": fails,
               "mean_tokens_per_call": round(statistics.mean(toks)) if toks else 0,
               "usd_per_call": round(statistics.mean(costs), 5) if costs else 0,
               "overall": round(spearman([truth[j] for j in keys],
                                          [scored[j] for j in keys]), 3)}
        for split in ("ours", "frontier", "canon"):
            ks = [j for j in keys if cls[j] == split]
            if len(ks) >= 8:
                row[split] = round(spearman([truth[j] for j in ks],
                                            [scored[j] for j in ks]), 3)
                row[f"n_{split}"] = len(ks)
        out[name] = row
        print(f"  {name:<20} ρ={row['overall']:+.3f}  ours={row.get('ours')}"
              f"  frontier={row.get('frontier')}  tok/call={row['mean_tokens_per_call']}"
              f"  $/call={row['usd_per_call']}", flush=True)

    for name, (model, rz) in CANDIDATES.items():
        await exam(name, model, rz)
    json.dump(out, open("results/judge_exam_p7.json", "w"), indent=1)
    print("\nwrote results/judge_exam_p7.json", flush=True)


asyncio.run(main())
