"""DadBench v2: asterisk removal.

Asterisk 1 (judge circularity): three NEUTRAL judges the policy never trained
against, bare ranking prompt, per-judge order randomization, agreement stats.
Asterisk 2 (eval-set leakage): 12 fresh topics frozen after all models; plus
an objective known-joke check against the public icanhazdadjoke corpus.

Run: python dadbench_v2.py
"""

import asyncio
import json
import pathlib
import random
import re
import urllib.request

from dotenv import load_dotenv

load_dotenv

import os

import tinker

from common import SYSTEM_PROMPT, POLICY_MODEL, get_policy_renderer, joke_messages, make_sampling_params, message_text
from grader import JokeGrader
from topics import CANON_ANCHORS, EVAL_TOPICS, TRAIN_TOPICS
from dadbench import OR_MODELS, R3_CHECKPOINT, _or_call

FRESH_TOPICS = [
    # everyday, never used anywhere in this project
    "submarines", "lighthouses", "dishwashers", "flamingos",
    "trampolines", "harmonicas", "snowmen", "parking meters",
    # obscure, same rule
    "the Oxford comma", "plate tectonics", "escrow accounts",
    "Robert's Rules of Order",
]
assert not set(FRESH_TOPICS) & (set(TRAIN_TOPICS) | set(EVAL_TOPICS))

NEUTRAL_JUDGES = [
    "google/gemini-3.1-pro-preview",
    "anthropic/claude-sonnet-5",
    "openai/gpt-5.6-terra",
]
NEUTRAL_PROMPT = """Here are {n} dad jokes. Rank them from best to worst, purely by your own
judgment of what makes a great dad joke.

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""

OR_KEY = os.environ["OPENROUTER_API_KEY"]


def _or_judge(model: str, prompt: str, temperature: float = 0.0) -> str:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": 8000,
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json"},
    )
    resp = json.load(urllib.request.urlopen(req, timeout=240))
    return (resp["choices"][0]["message"].get("content") or "")


async def neutral_rank(judge: str, jokes: list[str], seed: int) -> list[int] | None:
    """Rank with order randomization; returns indices into `jokes`, best first."""
    order = list(range(len(jokes)))
    random.Random(seed).shuffle(order)
    numbered = "\n".join(f"{i + 1}. {jokes[order[i]]}" for i in range(len(order)))
    prompt = NEUTRAL_PROMPT.format(n=len(jokes), jokes=numbered)
    for temp in (0.0, 0.3):
        try:
            raw = await asyncio.to_thread(_or_judge, judge, prompt, temp)
            end = raw.rfind("}")
            start = raw.rfind("{", 0, end)
            ranking = json.loads(raw[start:end + 1])["ranking"]
            idxs = [int(r) - 1 for r in ranking]
            if sorted(idxs) == list(range(len(jokes))):
                return [order[i] for i in idxs]  # un-shuffle
        except Exception:
            await asyncio.sleep(2)
    return None


def load_canon_corpus() -> list[set]:
    cache = pathlib.Path("results/canon_corpus.json")
    if cache.exists():
        jokes = json.load(open(cache))
    else:
        jokes, page = [], 1
        while page <= 30:
            req = urllib.request.Request(
                f"https://icanhazdadjoke.com/search?limit=30&page={page}",
                headers={"Accept": "application/json", "User-Agent": "DadBench research"},
            )
            data = json.load(urllib.request.urlopen(req, timeout=60))
            jokes += [r["joke"] for r in data["results"]]
            if page >= data["total_pages"]:
                break
            page += 1
        json.dump(jokes, open(cache, "w"))
    def grams(t):
        w = re.findall(r"[a-z']+", t.lower())
        return {tuple(w[i:i+3]) for i in range(len(w)-2)}
    return [grams(j) for j in jokes]


def corpus_known(joke: str, corpus: list[set]) -> bool:
    w = re.findall(r"[a-z']+", joke.lower())
    g = {tuple(w[i:i+3]) for i in range(len(w)-2)}
    if not g:
        return False
    return any(len(g & c) / len(g | c) > 0.35 for c in corpus if c)


async def generate_fresh() -> list[dict]:
    cache = pathlib.Path("results/dadbench_v2_gen.json")
    if cache.exists():
        return json.load(open(cache))
    sem = asyncio.Semaphore(24)

    async def or_gen(model):
        out = []
        for topic in FRESH_TOPICS:
            for slot in range(2):
                async with sem:
                    try:
                        r = await asyncio.to_thread(_or_call, model, topic)
                    except Exception as e:
                        r = {"joke": "", "reasoning_tokens": 0, "completion_tokens": 0,
                             "error": str(e)[:120]}
                out.append({"model": model, "topic": topic, "slot": slot, **r})
        print(f"  fresh gen: {model}")
        return out

    async def tk_gen(label, ckpt):
        renderer = get_policy_renderer()
        service = tinker.ServiceClient()
        client = await (service.create_sampling_client_async(model_path=ckpt) if ckpt
                        else service.create_sampling_client_async(base_model=POLICY_MODEL))
        params = make_sampling_params(renderer)

        async def one(topic):
            prompt = renderer.build_generation_prompt(joke_messages(topic))
            resp = await client.sample_async(prompt=prompt, num_samples=2, sampling_params=params)
            return [{"model": label, "topic": topic, "slot": s,
                     "joke": message_text(renderer.parse_response(seq.tokens)[0]),
                     "reasoning_tokens": None, "completion_tokens": len(seq.tokens)}
                    for s, seq in enumerate(resp.sequences)]
        nested = await asyncio.gather(*(one(t) for t in FRESH_TOPICS))
        print(f"  fresh gen: {label}")
        return [r for b in nested for r in b]

    rows = []
    for batch in await asyncio.gather(
            tk_gen("OURS:inkling-r3", R3_CHECKPOINT), tk_gen("inkling-base", None),
            *(or_gen(m) for m in OR_MODELS)):
        rows.extend(batch)
    json.dump(rows, open(cache, "w"), indent=2)
    return rows


async def tournament(rows: list[dict], setname: str, corpus) -> None:
    grader = JokeGrader()
    gsem = asyncio.Semaphore(16)

    async def gate(row):
        row["corpus_known"] = corpus_known(row["joke"], corpus) if row["joke"] else False
        if "disqualified" not in row:
            if not row["joke"]:
                row.update({"disqualified": True, "known_joke": False})
                return
            async with gsem:
                v = await grader.grade(row["topic"], row["joke"])
            row.update({"disqualified": v["disqualified"], "known_joke": v["known_joke"]})

    await asyncio.gather(*(gate(r) for r in rows))

    heats = {}
    for r in rows:
        heats.setdefault((r["topic"], r["slot"]), []).append(r)

    hsem = asyncio.Semaphore(6)

    async def run_heat(key, hrows):
        topic, slot = key
        entrants = [r for r in hrows if r["joke"] and not r["disqualified"]
                    and len(r["joke"].split()) <= 80]
        anchor = CANON_ANCHORS[sum(ord(c) for c in topic) % len(CANON_ANCHORS)]
        lineup = [r["joke"] for r in entrants] + [anchor]
        for judge in NEUTRAL_JUDGES:
            seed = hash((topic, slot, judge)) & 0xFFFF
            async with hsem:
                ranked = await neutral_rank(judge, lineup, seed)
            jkey = judge.split("/")[-1]
            if ranked is None:
                continue
            m = len(lineup)
            anchor_pos = ranked.index(m - 1)
            for pos, li in enumerate(ranked):
                if li == m - 1:
                    continue
                entrants[li][f"rankpct:{jkey}"] = 1 - pos / (m - 1)
                entrants[li][f"beatcanon:{jkey}"] = pos < anchor_pos
            for r in hrows:
                if r not in entrants:
                    r[f"rankpct:{jkey}"] = 0.0
                    r[f"beatcanon:{jkey}"] = False

    await asyncio.gather(*(run_heat(k, v) for k, v in heats.items()))
    json.dump(rows, open(f"results/dadbench_v2_{setname}.json", "w"), indent=2)

    # scoreboard
    jkeys = [j.split("/")[-1] for j in NEUTRAL_JUDGES]
    models = {r["model"] for r in rows}

    def col(model, key, f=lambda x: x):
        vals = [f(r[key]) for r in rows if r["model"] == model and r.get(key) is not None]
        return sum(vals) / len(vals) if vals else float("nan")

    def consensus(model):
        vals = [col(model, f"rankpct:{j}") for j in jkeys]
        vals = [v for v in vals if v == v]
        return sum(vals) / len(vals) if vals else float("nan")

    print(f"\n===== {setname} set: NEUTRAL-JUDGE leaderboard =====")
    print(f"{'model':<32} {'consensus':>9} " + " ".join(f"{j[:10]:>10}" for j in jkeys) +
          f" {'beatCanon':>9} {'judge_kn%':>9} {'corpus_kn%':>10}")
    for m in sorted(models, key=lambda x: -consensus(x)):
        bc = sum(col(m, f"beatcanon:{j}") for j in jkeys) / len(jkeys)
        print(f"{m:<32} {consensus(m):>9.3f} " +
              " ".join(f"{col(m, f'rankpct:{j}'):>10.3f}" for j in jkeys) +
              f" {bc:>9.2f} {col(m,'known_joke'):>8.1%} {col(m,'corpus_known'):>9.1%}")

    # inter-judge agreement (mean pairwise spearman over heats)
    try:
        from itertools import combinations
        cors = []
        for (a, b) in combinations(jkeys, 2):
            xs, ys = [], []
            for r in rows:
                if r.get(f"rankpct:{a}") is not None and r.get(f"rankpct:{b}") is not None:
                    xs.append(r[f"rankpct:{a}"]); ys.append(r[f"rankpct:{b}"])
            n = len(xs)
            mx, my = sum(xs)/n, sum(ys)/n
            num = sum((x-mx)*(y-my) for x, y in zip(xs, ys))
            den = (sum((x-mx)**2 for x in xs)*sum((y-my)**2 for y in ys))**0.5
            cors.append((f"{a[:8]}~{b[:8]}", num/den if den else float("nan")))
        print("inter-judge correlation:", ", ".join(f"{k} {v:.2f}" for k, v in cors))
    except Exception:
        pass


async def main():
    corpus = load_canon_corpus()
    print(f"canon corpus: {len(corpus)} jokes loaded")

    original = json.load(open("results/dadbench.json"))
    fresh = await generate_fresh()
    await tournament(original, "original", corpus)
    await tournament(fresh, "fresh", corpus)


if __name__ == "__main__":
    asyncio.run(main())
