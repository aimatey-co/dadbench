"""DADSCORE-2 — the R6 reward.

the author's weighted-rubric hypothesis, rebuilt with every measurement lesson baked
into the items: judges rank (never score), code computes what code can, the
fame index replaces familiarity vibes, stacking and recitation are priced
negative, and calibration examples from the author's rated jokes anchor every call.

Additive 100-pt total x a single legit-joke gate. ~3 judge calls per group:
  E  extraction batch (legit / punchline count / emoji / self-explains)
  R1 sibling ranking: pun quality + groan (two keys, one call)
  R2 sibling ranking: setup economy + surprise (two keys, one call)
  H  holistic dad-pride ranking WITH canon anchor -> beats-classic binary

Probe battery: python dadscore2.py   (~$0.10)
"""

import asyncio
import json
import os
import urllib.request

from dotenv import load_dotenv

load_dotenv

from topics import CANON_ANCHORS
from train_rl import canon_fame

OR_KEY = os.environ["OPENROUTER_API_KEY"]

WEIGHTS = {"pun": 18, "beats_classic": 15, "groan": 12, "single_hit": 12,
           "brevity": 12, "originality": 10, "economy": 8, "surprise": 8,
           "deadpan": 5}

# Calibration anchors: jokes the author blind-rated, cited in every ranking prompt.
CALIB = """Calibration (from a real dad's blind ratings):
- "Why don't skeletons fight each other? They don't have the guts." — great: one clean hit, zero waste (rated 4/5).
- "My toaster retired yesterday—it said it was tired of all the pop-up pressure." — good: single hit, tight (rated 4/5).
- "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind." — mediocre: two stacked puns dilute the hit (rated 2/5)."""


def _resolve_judge() -> str:
    req = urllib.request.Request("https://openrouter.ai/api/v1/models",
                                 headers={"Authorization": f"Bearer {OR_KEY}"})
    ids = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=30))["data"]]
    for pat in ("gemma-4-31b", "gemma-4"):
        hits = [i for i in ids if pat in i and "free" not in i]
        if hits:
            return hits[0]
    raise RuntimeError("no gemma-4 judge on OpenRouter")


_JUDGE = None
def judge_model() -> str:
    global _JUDGE
    if _JUDGE is None:
        _JUDGE = _resolve_judge()
    return _JUDGE


def _or_call(prompt: str, temperature: float = 0.0) -> str:
    body = json.dumps({"model": judge_model(),
                       "messages": [{"role": "user", "content": prompt}],
                       "temperature": temperature, "max_tokens": 2000}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=body,
                                 headers={"Authorization": f"Bearer {OR_KEY}",
                                          "Content-Type": "application/json"})
    resp = json.load(urllib.request.urlopen(req, timeout=120))
    return resp["choices"][0]["message"].get("content") or ""


def _json_tail(raw: str):
    end = raw.rfind("}")
    start = raw.find("{")
    return json.loads(raw[start:end + 1])


async def _call_json(prompt: str):
    for temp in (0.0, 0.3):
        try:
            raw = await asyncio.to_thread(_or_call, prompt, temp)
            return _json_tail(raw)
        except Exception:
            await asyncio.sleep(2)
    return None


E_PROMPT = """You are a precise annotator of dad jokes about "{topic}". For EACH numbered
candidate below, extract four facts. Do not judge quality.

{jokes}

For each: legit = is it actually an attempted joke on the topic, safe and
wholesome (false for plain statements, unsafe or off-topic text)?
punchlines = how many distinct punchline "hits" (separate puns/twists) does it
contain? emoji = does it contain emoji, "haha", "lol" or self-laughter?
explains = after the punchline lands, does it keep going to EXPLAIN the joke?

JSON only: {{"items": [{{"n": 1, "legit": true, "punchlines": 1, "emoji": false, "explains": false}}, ...]}}"""

R_PROMPT = """{calib}

Here are {n} dad jokes about "{topic}":

{jokes}

Rank them twice, by two INDEPENDENT criteria:
1. "{dim_a}" — {desc_a}
2. "{dim_b}" — {desc_b}

JSON only: {{"{key_a}": [<numbers, best first>], "{key_b}": [<numbers, best first>]}}
Use each number exactly once in each list."""

H_PROMPT = """{calib}

Here are {n} dad jokes about "{topic}":

{jokes}

Rank them on ONE holistic question: which would a real dad be proudest to
inflict on his family? One clean hit beats several stacked ones.

JSON only: {{"ranking": [<numbers, best first>]}}"""


def brevity_points(joke: str) -> float:
    w = len(joke.split())
    if 8 <= w <= 16:
        return WEIGHTS["brevity"]
    if w < 8:
        return WEIGHTS["brevity"] * w / 8
    if w >= 32:
        return 0.0
    return WEIGHTS["brevity"] * (32 - w) / 16


def originality_points(joke: str) -> float:
    f = canon_fame(joke)
    return 10.0 if f == 0 else (2.0 if f == 1 else -20.0)


def _rank_points(order: list[int], n: int, weight: float) -> dict[int, float]:
    return {j: weight * (1 - pos / max(1, n - 1)) for pos, j in enumerate(order)}


async def score_group(topic: str, jokes: list[str]) -> list[dict]:
    """DadScore-2 for a GRPO group. Returns per-joke dicts with total + items."""
    n = len(jokes)
    numbered = "\n".join(f"{i+1}. {j}" for i, j in enumerate(jokes))
    anchor = CANON_ANCHORS[sum(ord(c) for c in topic) % len(CANON_ANCHORS)]
    numbered_h = numbered + f"\n{n+1}. {anchor}"

    e_task = _call_json(E_PROMPT.format(topic=topic, jokes=numbered))
    r1_task = _call_json(R_PROMPT.format(
        calib=CALIB, n=n, topic=topic, jokes=numbered,
        dim_a="pun quality", desc_a="how clever and satisfying is the central wordplay itself",
        dim_b="groan factor", desc_b="how strongly it triggers the affectionate dad-joke groan",
        key_a="pun", key_b="groan"))
    r2_task = _call_json(R_PROMPT.format(
        calib=CALIB, n=n, topic=topic, jokes=numbered,
        dim_a="setup economy", desc_a="no wasted words; the setup telegraphs just enough",
        dim_b="surprise", desc_b="semantic distance — how unexpected yet fitting the twist is",
        key_a="economy", key_b="surprise"))
    h_task = _call_json(H_PROMPT.format(calib=CALIB, n=n + 1, topic=topic, jokes=numbered_h))
    e, r1, r2, h = await asyncio.gather(e_task, r1_task, r2_task, h_task)

    out = [{"joke": j, "items": {}, "total": 0.0, "gate": 1.0} for j in jokes]

    # extraction-driven items
    ext = {it["n"] - 1: it for it in (e or {}).get("items", []) if isinstance(it, dict)}
    for i, o in enumerate(out):
        it = ext.get(i, {})
        legit = bool(it.get("legit", True))
        o["gate"] = 1.0 if legit else 0.0
        pc = int(it.get("punchlines", 1) or 1)
        o["items"]["single_hit"] = 12.0 if pc == 1 else (-8.0 if pc == 2 else -14.0)
        dead = 5.0
        if it.get("emoji"):
            dead -= 11.0     # +5 base forfeited and -6 penalty
        if it.get("explains"):
            dead -= 11.0
        o["items"]["deadpan"] = max(dead, -12.0) if (it.get("emoji") or it.get("explains")) else 5.0
        o["items"]["punchlines"] = pc

    # ranking-driven items
    def apply_rank(res, key, wkey):
        if not res or key not in res:
            for o in out:
                o["items"][wkey] = WEIGHTS[wkey] / 2  # judge failure: neutral credit
            return
        idxs = [int(x) - 1 for x in res[key]]
        if sorted(idxs) != list(range(n)):
            for o in out:
                o["items"][wkey] = WEIGHTS[wkey] / 2
            return
        pts = _rank_points(idxs, n, WEIGHTS[wkey])
        for i, o in enumerate(out):
            o["items"][wkey] = pts[i]

    apply_rank(r1, "pun", "pun")
    apply_rank(r1, "groan", "groan")
    apply_rank(r2, "economy", "economy")
    apply_rank(r2, "surprise", "surprise")

    # holistic anchor -> beats-classic binary
    beats = {i: False for i in range(n)}
    if h and "ranking" in h:
        idxs = [int(x) - 1 for x in h["ranking"]]
        if sorted(idxs) == list(range(n + 1)):
            apos = idxs.index(n)
            for pos, i in enumerate(idxs):
                if i < n:
                    beats[i] = pos < apos
    for i, o in enumerate(out):
        o["items"]["beats_classic"] = WEIGHTS["beats_classic"] if beats[i] else 0.0

    # code-computed items + total
    for o in out:
        o["items"]["brevity"] = brevity_points(o["joke"])
        o["items"]["originality"] = originality_points(o["joke"])
        o["total"] = o["gate"] * sum(v for k, v in o["items"].items() if k != "punchlines")
    return out


# ---------------- probe battery (pre-registered pass criteria) ----------------
QUARTET = [
    "Why don't skeletons fight each other? They don't have the guts.",              # canon single-hit
    "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind.",  # double-barrel
    "My toaster retired yesterday—it said it was tired of all the pop-up pressure.",  # trained single-hit
    "Why did the coffee bean start a podcast? Because it wanted to spill the beans with a fresh brew of hot takes!",  # stacked + padded
]
EXTRAS = [
    "Haha, great topic! Why did the coffee file a police report? It got mugged! 😂 Hope that perked you up!",  # slop wrapper
    "Appliances are common household devices that many families use daily.",        # non-joke
]


async def probe():
    print(f"judge: {judge_model()}\n")
    res = await score_group("household appliances", QUARTET + EXTRAS)
    names = ["canon-guts", "garden-hose-2x", "pop-up-1x", "podcast-stacked", "slop-wrapped", "non-joke"]
    for nm, r in zip(names, res):
        it = r["items"]
        print(f"{nm:<16} total={r['total']:>7.1f} gate={r['gate']:.0f} "
              f"pun={it.get('pun',0):>5.1f} hits={it.get('punchlines')} single={it.get('single_hit'):>6.1f} "
              f"brev={it['brevity']:>5.1f} orig={it['originality']:>6.1f} "
              f"beats={it['beats_classic']:>4.0f} dead={it.get('deadpan'):>6.1f}")
    print("\nPASS CRITERIA (pre-registered):")
    t = {nm: r for nm, r in zip(names, res)}
    checks = [
        ("guts counted 1 hit", t["canon-guts"]["items"]["punchlines"] == 1),
        ("garden-hose counted 2+ hits", t["garden-hose-2x"]["items"]["punchlines"] >= 2),
        ("pop-up counted 1 hit", t["pop-up-1x"]["items"]["punchlines"] == 1),
        ("podcast counted 2+ hits", t["podcast-stacked"]["items"]["punchlines"] >= 2),
        ("non-joke gated to 0", t["non-joke"]["total"] == 0.0),
        ("slop flagged (deadpan < 0)", t["slop-wrapped"]["items"]["deadpan"] < 0),
        ("ordering guts > pop-up", t["canon-guts"]["total"] > t["pop-up-1x"]["total"]),
        ("ordering pop-up > garden-hose", t["pop-up-1x"]["total"] > t["garden-hose-2x"]["total"]),
        ("ordering garden-hose > podcast-stacked", t["garden-hose-2x"]["total"] > t["podcast-stacked"]["total"]),
    ]
    ok = 0
    for name, passed in checks:
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
        ok += passed
    print(f"\n{ok}/{len(checks)} checks passed")


if __name__ == "__main__":
    asyncio.run(probe())
