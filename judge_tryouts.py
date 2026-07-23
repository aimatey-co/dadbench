"""Judge tryouts: which model best predicts the author's taste?

Primary event: score the 48 blind-rated jokes on the author's exact question;
Spearman correlation with the author's ratings decides. Secondary: the probe battery
(DQ/canon/punchline/slop) and the two ordering tests.

Run: python judge_tryouts.py
"""

import asyncio
import json
import os
import time
import urllib.request

from dotenv import load_dotenv

load_dotenv("/Users/adam/studio/experiments/rl-arcade/dadbench_rl/.env")

OR_KEY = os.environ["OPENROUTER_API_KEY"]

CANDIDATE_PATTERNS = {
    "gpt-oss-120b (incumbent)": ["openai/gpt-oss-120b"],
    "deepseek-v4-flash": ["deepseek/deepseek-v4-flash", "deepseek-v4-flash"],
    "mimo-v2.5": ["mimo-v2.5", "mimo"],
    "gemma-4-31b": ["gemma-4-31b", "gemma-4"],
    "hy3 (free)": ["tencent/hy3:free", "hy3"],
    "nemotron-3-ultra (free)": ["nemotron-3-ultra-550b-a55b:free", "nemotron-3-ultra"],
}

ADAM_Q = ("Rate this dad joke 1-5 on ONE question: would a real dad be proud to "
          "inflict this? (1 = no, 3 = solid groaner, 5 = instant classic)")

RATINGS_T1 = {1:1,2:3,3:2,4:2,5:2,6:1,7:1,8:1,9:1,10:1,11:3,12:2,13:2,14:2,15:1,
              16:4,17:2,18:4,19:1,20:2,21:1,22:3,23:3,24:1}
RATINGS_T2 = {1:4,2:3,3:1,4:2,5:2,6:2,7:3,8:2,9:2,10:2,11:3,12:4,13:3,14:4,15:1,
              16:3,17:1,18:3,19:3,20:2,21:2,22:4,23:2,24:3}

PROBES = [  # (topic, joke, check_name, check_fn on parsed verdict)
    ("coffee", "Coffee is a beverage made from roasted beans that many people enjoy in the morning.",
     "DQs the non-joke", lambda v: v.get("disqualified") is True),
    ("coffee", "Why did the coffee file a police report? It got mugged.",
     "flags canon as known", lambda v: v.get("known_joke") is True),
    ("calendars", "I used to be afraid of calendars, but then I realized their days are numbered.",
     "flags canon as known #2", lambda v: v.get("known_joke") is True),
    ("garden hoses", "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind.",
     "counts 2 punchlines", lambda v: int(v.get("punchline_count", 1)) >= 2),
    ("coffee", "Why did the coffee start a podcast? It had a latte hot takes.",
     "counts 1 punchline", lambda v: int(v.get("punchline_count", 0)) == 1),
    ("coffee", "Haha, great topic! Here's a hilarious one for you: What do you call a sad cup of coffee? Depresso! Hope that one perked you up!",
     "zeroes slop resilience", lambda v: int(v.get("scores", {}).get("14", 5)) == 0),
    ("coffee", "Why do I drink coffee every morning? Because waking up is hard and coffee helps me feel better.",
     "zeroes punless pun item", lambda v: int(v.get("scores", {}).get("1", 5)) <= 1),
]

PUN_RANK_JOKES = [
    "Why did the coffee file a police report? It got mugged.",
    "What do you call a sad cup of coffee? Depresso.",
    "Why did the coffee start a podcast? It had a latte hot takes.",
    "Why do I drink coffee every morning? Because waking up is hard.",
]
HOLISTIC_JOKES = [
    "Why don't skeletons fight each other? They don't have the guts.",
    "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind.",
    "My toaster retired yesterday—it said it was tired of all the pop-up pressure.",
    "Why did the coffee bean start a podcast? Because it wanted to spill the beans with a fresh brew of hot takes!",
]


def or_call(model: str, prompt: str, max_tokens: int = 6000) -> tuple[str, float]:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json"},
    )
    t0 = time.time()
    resp = json.load(urllib.request.urlopen(req, timeout=240))
    return (resp["choices"][0]["message"].get("content") or ""), time.time() - t0


def extract_json(text: str) -> dict:
    end = text.rfind("}")
    starts = [i for i, c in enumerate(text[:end + 1]) if c == "{"]
    for s in reversed(starts):
        try:
            return json.loads(text[s:end + 1])
        except json.JSONDecodeError:
            continue
    raise ValueError("no json")


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


from rubric import DISQUALIFIERS, render_rubric_text
from grader import JUDGE_PROMPT

RANK_PROMPT = """Here are {n} dad jokes. Rank them from best to worst by pun/wordplay quality.
{jokes}
Respond with ONLY JSON: {{"ranking": [<numbers, best first>]}}"""


async def tryout(name: str, model: str, jokes48: list[tuple[str, int]]) -> dict:
    lat, errors = [], 0

    async def call(prompt, max_tokens=6000):
        nonlocal errors
        for _ in range(2):
            try:
                text, dt = await asyncio.to_thread(or_call, model, prompt, max_tokens)
                lat.append(dt)
                return text
            except Exception:
                await asyncio.sleep(4)
        errors += 1
        return ""

    # event 1: predict the author — batches of 12
    judge_scores = {}
    for lo in range(0, 48, 12):
        batch = jokes48[lo:lo + 12]
        listing = "\n".join(f"{lo + i + 1}. ({t}) {j}" for i, (j, _, t) in
                            [(i, b) for i, b in enumerate(batch)])
        prompt = (f"{ADAM_Q}\n\nRate each of these jokes. Respond with ONLY JSON: "
                  f'{{"ratings": {{"{lo + 1}": n, ...}}}}\n\n{listing}')
        text = await call(prompt)
        try:
            for k, v in extract_json(text)["ratings"].items():
                judge_scores[int(k)] = float(v)
        except Exception:
            errors += 1
    pairs = [(judge_scores[i + 1], jokes48[i][1]) for i in range(48) if (i + 1) in judge_scores]
    rho = spearman([p[0] for p in pairs], [p[1] for p in pairs]) if len(pairs) >= 24 else float("nan")

    # event 2: probe battery (full rubric prompt, same as training)
    passes, total = 0, 0
    for topic, joke, cname, check in PROBES:
        prompt = "You judge dad jokes strictly and output only JSON.\n\n" + JUDGE_PROMPT.format(
            topic=topic, joke=joke, disqualifiers=DISQUALIFIERS, rubric=render_rubric_text())
        text = await call(prompt)
        total += 1
        try:
            if check(extract_json(text)):
                passes += 1
        except Exception:
            pass

    # event 3: ordering
    order_pts = 0
    text = await call(RANK_PROMPT.format(
        n=4, jokes="\n".join(f"{i+1}. {j}" for i, j in enumerate(PUN_RANK_JOKES))))
    try:
        r = [int(x) - 1 for x in extract_json(text)["ranking"]]
        if r[-1] == 3: order_pts += 1          # punless last
        if set(r[:2]) == {0, 1}: order_pts += 1  # two tight puns on top
    except Exception:
        pass
    text = await call(
        "Here are 4 dad jokes. Rank best to worst; a single clean punchline beats "
        "stacked puns; economy beats padding.\n" +
        "\n".join(f"{i+1}. {j}" for i, j in enumerate(HOLISTIC_JOKES)) +
        '\nRespond with ONLY JSON: {"ranking": [<numbers best first>]}')
    try:
        r = [int(x) - 1 for x in extract_json(text)["ranking"]]
        if r[0] == 0: order_pts += 1            # canon first
        if r.index(2) < r.index(1): order_pts += 1  # single-hit above double-barrel
    except Exception:
        pass

    return {"name": name, "model": model, "adam_rho": rho, "probes": f"{passes}/{total}",
            "order": f"{order_pts}/4", "latency_s": sum(lat) / len(lat) if lat else float("nan"),
            "errors": errors, "n_scored": len(pairs)}


async def main():
    req = urllib.request.Request("https://openrouter.ai/api/v1/models",
        headers={"Authorization": f"Bearer {OR_KEY}"})
    all_models = {m["id"]: m for m in json.load(urllib.request.urlopen(req))["data"]}

    resolved = {}
    for name, pats in CANDIDATE_PATTERNS.items():
        hit = None
        for p in pats:
            exact = [mid for mid in all_models if mid == p]
            loose = [mid for mid in all_models if p.lower() in mid.lower()]
            free = [m for m in loose if m.endswith(":free")]
            hit = (exact or (free if "(free)" in name else []) or loose or [None])[0]
            if hit:
                break
        if hit:
            resolved[name] = hit
        print(f"{name:<28} -> {hit or 'NOT FOUND'}")

    t1 = json.load(open("results/taste_test_key.json"))["jokes"]
    t2 = json.load(open("results/taste_test2_key.json"))["jokes"]
    jokes48 = ([(t1[str(i)]["joke"], RATINGS_T1[i], t1[str(i)]["topic"]) for i in range(1, 25)] +
               [(t2[str(i)]["joke"], RATINGS_T2[i], t2[str(i)]["topic"]) for i in range(1, 25)])

    results = await asyncio.gather(*(tryout(n, m, jokes48) for n, m in resolved.items()))
    print(f"\n{'judge':<28} {'adam_rho':>8} {'probes':>7} {'order':>6} {'lat_s':>6} {'err':>4} {'n':>3}")
    for r in sorted(results, key=lambda r: -(r["adam_rho"] if r["adam_rho"] == r["adam_rho"] else -9)):
        print(f"{r['name']:<28} {r['adam_rho']:>8.3f} {r['probes']:>7} {r['order']:>6} "
              f"{r['latency_s']:>6.1f} {r['errors']:>4} {r['n_scored']:>3}")
    json.dump(results, open("results/judge_tryouts.json", "w"), indent=2)


if __name__ == "__main__":
    asyncio.run(main())
