"""P7 clean-from-birth rebuild.

Muse retired as judge (re-exam: tied with capped mimo at 2x the price, and the
original P6 exam ran judges on uncontrolled reasoning defaults — same confound
as the generation side). Panel v2 = mimo-v2.5-pro + qwen3.7-plus +
nemotron-3-ultra, ALL with reasoning capped at 2048 (judge-side parity, new).
Everything the old panel judged is re-judged; muse-era artifacts stay on disk
as archive, all v2 outputs are new files.

Stages (run in order):
  .venv/bin/python p7clean.py heats    # re-judge P6 heats -> p6_rankings_v2.json
  .venv/bin/python p7clean.py ladders  # rebuild + infuse + prune -> ladders_v2.json
  .venv/bin/python p7clean.py gate     # certification gates on ladders_v2
  .venv/bin/python p7clean.py musegen  # muse-as-contestant 13th row generation
"""
import asyncio
import collections
import json
import math
import pathlib
import statistics
import sys
import urllib.request

from dotenv import load_dotenv

load_dotenv
import os

import dadbench_v2
from topics import CANON_ANCHORS

# ---- panel v2 + judge-side reasoning parity (monkeypatched into dadbench_v2
# so every downstream consumer of neutral_rank inherits it) ----
PANEL_V2 = {"mimo-v2.5-pro": "xiaomi/mimo-v2.5-pro",
            "qwen3.7-plus": "qwen/qwen3.7-plus",
            "nemotron-3-ultra": "nvidia/nemotron-3-ultra-550b-a55b"}
JUDGE_REASONING = {"max_tokens": 2048}
OR_KEY = os.environ["OPENROUTER_API_KEY"]


# Provider pins from measured TPS: Baseten serves nemotron 2-3x faster
# than any alternative; DeepInfra tops mimo. Fallbacks stay allowed so a
# provider outage degrades to slow instead of stalled.
PROVIDER_PIN = {"nvidia/nemotron-3-ultra-550b-a55b": ["Baseten"],
                "xiaomi/mimo-v2.5-pro": ["DeepInfra", "AtlasCloud"]}


def _or_judge_capped(model: str, prompt: str, temperature: float = 0.0) -> str:
    last = None
    for rz in (JUDGE_REASONING, None):
        payload = {"model": model, "temperature": temperature, "max_tokens": 8000,
                   "messages": [{"role": "user", "content": prompt}]}
        if model in PROVIDER_PIN:
            payload["provider"] = {"order": PROVIDER_PIN[model],
                                   "allow_fallbacks": True}
        if rz:
            payload["reasoning"] = rz
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {OR_KEY}",
                     "Content-Type": "application/json"})
        try:
            resp = json.load(urllib.request.urlopen(req, timeout=240))
            return (resp["choices"][0]["message"].get("content") or "")
        except Exception as e:
            last = e
    raise last


dadbench_v2._or_judge = _or_judge_capped
dadbench_v2.NEUTRAL_PROMPT = """Here are {n} dad jokes. Rank them from best to worst on ONE question:
which would a real dad be proudest to inflict on his family?

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""
from dadbench_v2 import neutral_rank  # noqa: E402  (after monkeypatch)

RANKINGS_V2 = pathlib.Path("results/p6_rankings_v2.json")
LADDERS_V2 = pathlib.Path("results/ladders_v2.json")
# Cheap-panel economics: reliability comes from repeats, not judge pedigree.
# JPASSES=3 adds a third heat pass on resume (the `have` check skips 0/1).
JPASSES = int(os.environ.get("JPASSES", "2"))


def usable(j):
    return bool(j) and len(j.split()) <= 80 and "<|" not in j


# ------------------------------------------------------------------ heats
async def heats():
    jokes = json.load(open("results/dadbench_p6_gen_matched.json"))
    rankings = json.load(open(RANKINGS_V2)) if RANKINGS_V2.exists() else []
    have = {(r["track"], r["pid"], r["slot"], r["judge"], r["pass"]) for r in rankings}
    hs = {}
    for r in jokes:
        r["usable"] = usable(r["joke"])
        hs.setdefault((r["track"], r["pid"], r["slot"]), []).append(r)
    sem = asyncio.Semaphore(16)
    lock = asyncio.Lock()
    done = 0
    todo = [(k, v, jn, jm, p) for k, v in hs.items() for jn, jm in PANEL_V2.items()
            for p in range(JPASSES) if (k[0], k[1], k[2], jn, p) not in have]
    print(f"panel v2: {PANEL_V2}", flush=True)
    print(f"judging: {len(todo)} rankings ({len(hs)} heats)", flush=True)

    async def one(key, hrows, jname, jmodel, p):
        nonlocal done
        track, pid, slot = key
        entrants = [r for r in hrows if r["usable"]]
        forfeits = [r["model"] for r in hrows if not r["usable"]]
        anchor = CANON_ANCHORS[sum(ord(c) for c in pid) % len(CANON_ANCHORS)]
        lineup = [r["joke"] for r in entrants] + [anchor]
        seed = hash((pid, slot, jname, p, "p6v2")) & 0xFFFF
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
            if done % 100 == 0:
                print(f"  judged {done}/{len(todo)}", flush=True)
                json.dump(rankings, open(RANKINGS_V2, "w"), indent=1)

    await asyncio.gather(*(one(*t) for t in todo))
    json.dump(rankings, open(RANKINGS_V2, "w"), indent=1)
    valid = sum(1 for r in rankings if r.get("order"))
    per_judge = collections.Counter()
    per_judge_ok = collections.Counter()
    for r in rankings:
        per_judge[r["judge"]] += 1
        if r.get("order"):
            per_judge_ok[r["judge"]] += 1
    print(f"done: {valid}/{len(rankings)} valid rankings", flush=True)
    for jn in PANEL_V2:
        print(f"  parse rate {jn}: {per_judge_ok[jn]}/{per_judge[jn]}", flush=True)


# ------------------------------------------------------------------ ladders
TOPIC_KEY = {
 'giraffes': 'giraffe', 'coffee': 'coffee', 'calendars': 'calendar',
 'escalators': 'escalator', 'printers': 'printer', 'seagulls': 'seagull',
 'avocados': 'avocado', 'octopuses': 'octopus', 'mattresses': 'mattress',
 'snowmen': 'snowman', 'trampolines': 'trampolin', 'harmonicas': 'harmonica',
 'submarines': 'submarine', 'mailboxes': 'mailbox', 'dishwashers': 'dishwasher',
 'flamingos': 'flamingo', 'lighthouses': 'lighthouse', 'parking meters': 'parking',
 'wifi routers': 'router', 'garden hoses': 'hose', 'plate tectonics': 'tectonic',
 'solipsism': 'solipsis', 'escrow accounts': 'escrow',
 "Robert's Rules of Order": 'rules of order', 'non-Newtonian fluids': 'newtonian',
 'actuarial life tables': 'actuar', 'maritime salvage law': 'salvage',
 'the Oxford comma': 'comma',
}
OURS_MODELS = {'OURS:r4', 'OURS:r5', 'inkling-base'}


def build_base_ladders():
    jokes = json.load(open('results/dadbench_p6_gen_matched.json'))
    ranks = [r for r in json.load(open(RANKINGS_V2)) if r.get('order')]
    pos = collections.defaultdict(list)
    anchor_pct = collections.defaultdict(list)
    for r in ranks:
        n_all = len(r['order']) + len(r.get('forfeits', []))
        for p, m in enumerate(r['order']):
            pos[(r['track'], r['pid'], r['slot'], m)].append(1 - p / max(1, n_all - 1))
        anchor_pct[(r['track'], r['pid'])].append(1 - r['anchor_pos'] / n_all)
    jtext = {(j['track'], j['pid'], j['slot'], j['model']): j['joke'] for j in jokes}
    ladders = {}
    for (track, pid), _ in anchor_pct.items():
        pool = []
        for k, v in pos.items():
            if k[0] == track and k[1] == pid and k[3] not in OURS_MODELS:
                t = jtext.get(k, '')
                if usable(t):
                    pool.append({'value': round(statistics.mean(v), 4), 'joke': t,
                                 'source': k[3]})
        pool.sort(key=lambda x: x['value'])
        targets = [0.05, 0.20, 0.35, 0.50, 0.62, 0.75, 0.87, 0.97]
        rungs, used = [], set()
        for t in targets:
            idx = min(range(len(pool)),
                      key=lambda i: abs(i / (len(pool) - 1) - t) + (10 if i in used else 0))
            used.add(idx)
            rungs.append(pool[idx])
        anchor = CANON_ANCHORS[sum(ord(c) for c in pid) % len(CANON_ANCHORS)]
        rungs.append({'value': round(statistics.mean(anchor_pct[(track, pid)]), 4),
                      'joke': anchor, 'source': 'canon-anchor'})
        rungs.sort(key=lambda x: x['value'])
        ladders[f"{track}|{pid}"] = rungs
    return ladders


def canon_candidates():
    corpus = json.load(open('results/canon_index.json'))
    out = collections.defaultdict(list)
    seen = set()
    for c in corpus:
        t = c['joke'].strip()
        key = t.lower()[:60]
        if key in seen or not (4 <= len(t.split()) <= 40):
            continue
        for pid, kw in TOPIC_KEY.items():
            if kw in t.lower():
                out[pid].append(t)
                seen.add(key)
                break
    return {pid: v[:4] for pid, v in out.items() if v}


def prune(rungs, target=7, min_gap=0.08):
    rungs = sorted(rungs, key=lambda r: r['value'])
    for gap in (min_gap, 0.06, 0.04):
        kept = [rungs[0]]
        for r in rungs[1:-1]:
            if r['value'] - kept[-1]['value'] >= gap:
                kept.append(r)
        if rungs[-1]['value'] - kept[-1]['value'] >= gap / 2:
            kept.append(rungs[-1])
        else:
            kept[-1] = rungs[-1]
        if len(kept) >= 6:
            break
    while len(kept) > target:
        gaps = [(kept[i + 1]['value'] - kept[i - 1]['value'], i)
                for i in range(1, len(kept) - 1)]
        kept.pop(min(gaps)[1])
    return kept


def interp_score(rungs, order):
    n = len(rungs)
    ranked_vals = [None if li == n else rungs[li]['value'] for li in order]
    i = ranked_vals.index(None)
    above = next((v for v in reversed(ranked_vals[:i]) if v is not None), None)
    below = next((v for v in ranked_vals[i + 1:] if v is not None), None)
    if above is None and below is None:
        return None
    if above is None:
        return min(1.0, below + 0.05)
    if below is None:
        return max(0.0, above - 0.05)
    return (above + below) / 2


async def infuse_place(sem, rungs, candidate, seed):
    vals = []
    for jn, jm in PANEL_V2.items():
        lineup = [r['joke'] for r in rungs] + [candidate]
        async with sem:
            ranked = await neutral_rank(jm, lineup, (seed + hash(jn)) & 0xFFFF)
        if ranked is None:
            continue
        v = interp_score(rungs, ranked)
        if v is not None:
            vals.append(v)
    return vals


async def ladders_stage():
    sem = asyncio.Semaphore(16)
    ladders = build_base_ladders()
    print(f"base ladders: {len(ladders)}", flush=True)
    cands = canon_candidates()
    n_added = 0

    async def infuse(pid, texts):
        nonlocal n_added
        key = f"topics|{pid}"
        if key not in ladders:
            return
        for t in texts:
            vals = await infuse_place(sem, ladders[key], t, hash((pid, t, 'v2')))
            if len(vals) >= 2 and statistics.pstdev(vals) < 0.18:
                ladders[key].append({'value': round(statistics.mean(vals), 4),
                                     'joke': t, 'source': 'canon-corpus'})
                n_added += 1
        ladders[key].sort(key=lambda x: x['value'])

    await asyncio.gather(*(infuse(pid, ts) for pid, ts in cands.items()))
    print(f"canon rungs added: {n_added}", flush=True)
    pruned = {k: prune(v) for k, v in ladders.items()}
    sizes = collections.Counter(len(v) for v in pruned.values())
    json.dump(pruned, open(LADDERS_V2, 'w'), indent=1)
    print(f"pruned ladders written: {dict(sizes)} -> {LADDERS_V2}", flush=True)


# ------------------------------------------------------------------ gate
def crossing_score(rung_stats):
    pts = [(v, w / t) for v, w, t in rung_stats if t]
    if not pts:
        return None
    pts.sort()
    rates = [p[1] for p in pts]
    for i in range(1, len(rates)):
        rates[i] = min(rates[i], rates[i - 1])
    if rates[0] < 0.5:
        return max(0.0, pts[0][0] - 0.03)
    if rates[-1] >= 0.5:
        return min(1.0, pts[-1][0] + 0.03)
    for i in range(1, len(pts)):
        if rates[i] < 0.5 <= rates[i - 1]:
            v0, r0 = pts[i - 1][0], rates[i - 1]
            v1, r1 = pts[i][0], rates[i]
            if r0 == r1:
                return (v0 + v1) / 2
            return v0 + (r0 - 0.5) * (v1 - v0) / (r0 - r1)
    return None


def pearson(pairs):
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else float("nan")


async def place6(sem, ladders, lkey, joke, salt, passes=2):
    rungs = ladders.get(lkey)
    if not rungs:
        return None
    lineup = [r["joke"] for r in rungs] + [joke]
    n = len(rungs)
    comp = collections.defaultdict(lambda: [0, 0, 0, 0])

    # Depth-first: all of a joke's placements fire CONCURRENTLY so each joke
    # finishes in ~1 call-time, caches immediately, and a kill loses only
    # in-flight jokes. (The old sequential walk made the whole run traverse
    # judge-by-judge breadth-first — hours of invisible progress; 2026-07-21.)
    async def one_call(jn, jm, p):
        try:
            async with sem:
                ranked = await asyncio.wait_for(
                    neutral_rank(jm, lineup, hash((lkey, jn, p, salt)) & 0xFFFF),
                    timeout=300)
        except asyncio.TimeoutError:
            ranked = None
        return p, ranked

    results = await asyncio.gather(*(one_call(jn, jm, p)
                                     for jn, jm in PANEL_V2.items()
                                     for p in range(passes)))
    for p, ranked in results:
        if ranked is None:
            continue
        cpos = ranked.index(n)
        for pos_, li in enumerate(ranked):
            if li == n:
                continue
            s = 0 if p == 0 else 2
            comp[li][s] += int(pos_ > cpos)
            comp[li][s + 1] += 1
    return comp


def comp_score(ladders, lkey, comp, half=None):
    vals = ladders[lkey]
    st = []
    for li, (wa, ta, wb, tb) in comp.items():
        v = vals[int(li)]["value"]
        st.append((v, wa, ta) if half == 0 else (v, wa + wb, ta + tb))
    return crossing_score(st)


async def gate():
    ladders = json.load(open(LADDERS_V2))
    sem = asyncio.Semaphore(16)
    r6 = [r for r in json.load(open("results/r6sup_gen.json")) if usable(r["joke"])]
    print(f"gate: {len(r6)} R6 jokes, 6 placements each", flush=True)

    scores, halfA, halfB = {}, {}, {}

    async def one(row):
        lkey = f"{row['track']}|{row['pid']}"
        k = (row["track"], row["pid"], row["slot"])
        comp = await place6(sem, ladders, lkey, row["joke"], f"g|{k}")
        if comp is None:
            return
        s = comp_score(ladders, lkey, comp)
        if s is not None:
            scores[k] = s
        a = comp_score(ladders, lkey, comp, half=0)
        bst = [(ladders[lkey][int(li)]["value"], wb, tb)
               for li, (wa, ta, wb, tb) in comp.items()]
        b = crossing_score(bst)
        if a is not None and b is not None:
            halfA[k], halfB[k] = a, b

    await asyncio.gather(*(one(r) for r in r6))

    both = [(halfA[k], halfB[k]) for k in halfA if k in halfB]
    r_half = pearson(both)
    r_full = 2 * r_half / (1 + r_half) if r_half == r_half else float("nan")
    print(f"\nGATE 1 split-half (n={len(both)}): r={r_half:.3f} -> full-6 "
          f"(Spearman-Brown): {r_full:.3f}  [bar: half must beat 0.59-equivalent"
          f" -> full >= ~0.74 to match v1.1's 0.735]", flush=True)

    integ = []

    async def integrity(lkey):
        rungs = ladders[lkey]
        lineup = [r["joke"] for r in rungs]
        jm = list(PANEL_V2.values())[hash(lkey) % 3]
        async with sem:
            ranked = await neutral_rank(jm, lineup, hash((lkey, "integ2")) & 0xFFFF)
        if ranked is None:
            return
        n = len(rungs)
        xs = [n - 1 - li for li in ranked]
        ys = list(range(n))
        mx, my = statistics.mean(xs), statistics.mean(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = (statistics.pstdev(xs) * statistics.pstdev(ys) * n) or 1
        integ.append(num / den)

    await asyncio.gather(*(integrity(k) for k in ladders))
    print(f"GATE 2 blind integrity (n={len(integ)}): mean rho = "
          f"{statistics.mean(integ):.3f}  [v1.1 was 0.746]", flush=True)

    # Gate 3: sibling triangulation — R6 (from gate 1) vs r5 vs base samples
    p6g = json.load(open("results/dadbench_p6_gen_matched.json"))
    sib = {}
    for m in ("OURS:r5", "inkling-base"):
        rows = [r for r in p6g if r["model"] == m and usable(r["joke"])]
        sib[m] = rows[:: max(1, len(rows) // 40)][:40]

    sibscores = collections.defaultdict(list)

    async def sib_one(m, row):
        lkey = f"{row['track']}|{row['pid']}"
        comp = await place6(sem, ladders, lkey, row["joke"],
                            f"s|{m}|{row['pid']}|{row['slot']}", passes=1)
        if comp is None:
            return
        s = comp_score(ladders, lkey, comp)
        if s is not None:
            sibscores[m].append(s)

    await asyncio.gather(*(sib_one(m, r) for m, rows in sib.items() for r in rows))
    r6mean = statistics.mean(scores.values())
    print(f"GATE 3 triangulation: R6={r6mean:.3f} (n={len(scores)})  "
          f"r5={statistics.mean(sibscores['OURS:r5']):.3f} "
          f"(n={len(sibscores['OURS:r5'])})  "
          f"base={statistics.mean(sibscores['inkling-base']):.3f} "
          f"(n={len(sibscores['inkling-base'])})  "
          f"[expect R6~r5, both > base]", flush=True)

    json.dump({"split_half": round(r_half, 3), "full6": round(r_full, 3),
               "integrity": round(statistics.mean(integ), 3),
               "r6_mean": round(r6mean, 3),
               "r5_mean": round(statistics.mean(sibscores["OURS:r5"]), 3),
               "base_mean": round(statistics.mean(sibscores["inkling-base"]), 3),
               "r6_scores": {f"{k[0]}|{k[1]}|{k[2]}": round(v, 4)
                              for k, v in scores.items()}},
              open("results/p7_gate_v2.json", "w"), indent=1)
    print("wrote results/p7_gate_v2.json", flush=True)


# ------------------------------------------------------------------ musegen
async def musegen():
    from dadbench_p6 import _or_call_matched
    from dadbench_p7 import p7_prompts, GEN_CACHE
    rows = json.load(open(GEN_CACHE))
    have = {(r["model"], r["track"], r["pid"], r["slot"]) for r in rows}
    sem = asyncio.Semaphore(10)
    lock = asyncio.Lock()

    async def one(track, pid, text, slot):
        joke, rt, ct = "", 0, 0
        for attempt in range(3):
            try:
                async with sem:
                    r = await asyncio.to_thread(_or_call_matched,
                                                "meta/muse-spark-1.1", text)
                joke = (r.get("joke") or "").strip()
                rt, ct = r.get("reasoning_tokens", 0), r.get("completion_tokens", 0)
                if joke:
                    break
            except Exception:
                await asyncio.sleep(3 * (attempt + 1))
        async with lock:
            rows.append({"model": "muse-spark-1.1", "track": track, "pid": pid,
                         "slot": slot, "effort": None, "joke": joke,
                         "reasoning_tokens": rt, "completion_tokens": ct})

    tasks = [one(track, pid, text, slot) for track, pid, text in p7_prompts()
             for slot in range(3)
             if ("muse-spark-1.1", track, pid, slot) not in have]
    print(f"muse contestant: {len(tasks)} generations", flush=True)
    await asyncio.gather(*tasks)
    json.dump(rows, open(GEN_CACHE, "w"), indent=1)
    ok = sum(1 for r in rows if r["model"] == "muse-spark-1.1" and usable(r["joke"]))
    print(f"done: {ok} usable muse jokes", flush=True)


# ------------------------------------------------------------------ judge
TINKER_SET = {"OURS:R6", "OURS:r5", "inkling-base"}
PLACE_V2 = pathlib.Path("results/p7_placements_v2.json")


def rkey(r):
    return f"{r['model']}|{r['track']}|{r['pid']}|{r['slot']}|{r.get('effort')}"


async def judge():
    ladders = json.load(open(LADDERS_V2))
    rows = [r for r in json.load(open("results/dadbench_p7_gen.json"))
            if usable(r["joke"])]
    placed = json.load(open(PLACE_V2)) if PLACE_V2.exists() else {}
    # Big dedicated executor: wait_for abandons (not kills) hung threads, so
    # the pool needs headroom or leaked getaddrinfo hangs re-clog it.
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_event_loop().set_default_executor(ThreadPoolExecutor(max_workers=96))
    sem = asyncio.Semaphore(int(os.environ.get("JUDGE_CONC", "48")))
    lock = asyncio.Lock()
    done = [0]
    todo = [r for r in rows if rkey(r) not in placed]
    # Sharded mode: long-lived processes rot (sockets poison after ~300 jokes,
    # twice observed 2026-07-21). MAX_JOKES bounds each invocation; the driver
    # relaunches fresh processes until the cache is complete.
    cap = int(os.environ.get("MAX_JOKES", "0"))
    remaining = len(todo)
    if cap:
        todo = todo[:cap]
    print(f"panel v2, 9-placement field: {remaining} remaining, "
          f"this batch {len(todo)} ({len(placed)} cached)", flush=True)

    async def one(r):
        # field rows (frontier incl. muse contestant, tinker@0.9): 3 judges x 3
        # passes = 9 placements; legacy 50x3 sweep arms: 1 pass. E1 cells
        # (slots 10-12, Entry 51) get the full protocol regardless of effort.
        passes = 3 if (r.get("effort") in (None, 0.9) or r.get("slot", 0) >= 10) else 1
        comp = await place6(sem, ladders, f"{r['track']}|{r['pid']}", r["joke"],
                            f"p7v2|{rkey(r)}", passes=passes)
        async with lock:
            if comp is not None:
                placed[rkey(r)] = {str(k): v for k, v in comp.items()}
            done[0] += 1
            if done[0] % 100 == 0:
                json.dump(placed, open(PLACE_V2, "w"))
                print(f"  placed {done[0]}/{len(todo)}", flush=True)

    await asyncio.gather(*(one(r) for r in todo))
    json.dump(placed, open(PLACE_V2, "w"))
    print(f"done: {len(placed)} placements stored", flush=True)


def board():
    from dadbench_v5 import FRONTIER
    ladders = json.load(open(LADDERS_V2))
    gen = json.load(open("results/dadbench_p7_gen.json"))
    rows = {rkey(r): r for r in gen}
    placed = json.load(open(PLACE_V2))
    field_models = list(FRONTIER) + ["muse-spark-1.1"] + sorted(TINKER_SET)
    scores = collections.defaultdict(list)
    curves = collections.defaultdict(list)
    tokens = collections.defaultdict(list)
    for k, comp in placed.items():
        r = rows[k]
        lkey = f"{r['track']}|{r['pid']}"
        comp = {int(li): v for li, v in comp.items()}
        m, e = r["model"], r.get("effort")
        s = comp_score(ladders, lkey, comp)
        if s is None:
            continue
        if e in (None, 0.9):
            scores[m].append(s)
        if m in TINKER_SET:
            cs = comp_score(ladders, lkey, comp, half=0) if e == 0.9 else s
            if cs is not None:
                curves[(m, e)].append(cs)
            tokens[(m, e)].append(r.get("completion_tokens", 0))

    import random as rnd

    def ci(vals, n=2000):
        rr = rnd.Random(7)
        ms = sorted(statistics.mean(rr.choices(vals, k=len(vals))) for _ in range(n))
        return ms[int(0.025 * n)], ms[int(0.975 * n)]

    out = {"board": [], "curves": {}, "attrition": {}}
    print("\n=== P7 LADDER BOARD v2 (9 placements, permanent units) ===")
    for m in sorted(scores, key=lambda x: -statistics.mean(scores[x])):
        v = scores[m]
        lo, hi = ci(v)
        out["board"].append({"model": m, "mean": round(statistics.mean(v), 3),
                             "ci": [round(lo, 3), round(hi, 3)], "n": len(v)})
        print(f"  {m:<18} {statistics.mean(v):.3f}  [{lo:.3f},{hi:.3f}]  n={len(v)}")
    print("\n=== EFFORT CURVES (3-placement points) ===")
    for m in sorted(TINKER_SET):
        pts = []
        for e in (0.2, 0.5, 0.9, 0.99):
            v = curves.get((m, e), [])
            t = tokens.get((m, e), [])
            if v:
                pts.append({"effort": e, "mean": round(statistics.mean(v), 3),
                            "n": len(v),
                            "mean_tokens": round(statistics.mean(t)) if t else 0})
        out["curves"][m] = pts
        print(f"  {m}: " + "  ".join(
            f"e{p['effort']}={p['mean']:.3f}(n={p['n']},tok={p['mean_tokens']})"
            for p in pts))
    for m in sorted(TINKER_SET):
        for e in (0.2, 0.5, 0.9, 0.99):
            arm = [r for r in gen if r["model"] == m and r.get("effort") == e]
            bad = sum(1 for r in arm if not usable(r["joke"]))
            if arm:
                out["attrition"][f"{m}|{e}"] = {"n": len(arm), "filtered": bad}
    json.dump(out, open("results/p7_board_v2.json", "w"), indent=1)
    print("\nwrote results/p7_board_v2.json")


# ------------------------------------------------------------------ topup
async def topup():
    """Merge salvaged calls (results/p7_salvage.json), buy only the missing
    (judge, pass) calls per joke, write standard comps into the cache."""
    ladders = json.load(open(LADDERS_V2))
    salvage = json.load(open("results/p7_salvage.json"))
    rows = {rkey(r): r for r in json.load(open("results/dadbench_p7_gen.json"))
            if usable(r["joke"])}
    placed = json.load(open(PLACE_V2)) if PLACE_V2.exists() else {}
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_event_loop().set_default_executor(ThreadPoolExecutor(max_workers=96))
    sem = asyncio.Semaphore(int(os.environ.get("JUDGE_CONC", "48")))
    lock = asyncio.Lock()
    done = [0]
    todo = [k for k in rows if k not in placed]
    bought = [0]
    print(f"topup: {len(todo)} jokes uncached, {len(salvage)} have salvage",
          flush=True)

    async def one(k):
        r = rows[k]
        lkey = f"{r['track']}|{r['pid']}"
        rungs = ladders.get(lkey)
        if rungs is None:
            return
        target = 3 if r.get("effort") in (None, 0.9) else 1
        lineup = [x["joke"] for x in rungs] + [r["joke"]]
        n = len(rungs)
        comp = collections.defaultdict(lambda: [0, 0, 0, 0])
        byj = salvage.get(k, {})

        def add(calls_slotA, comp_call):
            s = 0 if calls_slotA else 2
            for li, (w, t) in comp_call.items():
                comp[int(li)][s] += w
                comp[int(li)][s + 1] += t

        needs = []
        for jn, jm in PANEL_V2.items():
            calls = byj.get(jn, [])[:target]
            for i, c in enumerate(calls):
                add(i == 0, c)
            for p in range(len(calls), target):
                needs.append((jn, jm, p, len(calls) == 0 and p == 0))

        async def buy(jn, jm, p, is_a):
            try:
                async with sem:
                    ranked = await asyncio.wait_for(
                        neutral_rank(jm, lineup,
                                     hash((lkey, jn, p, f"t|{k}")) & 0xFFFF),
                        timeout=300)
            except asyncio.TimeoutError:
                ranked = None
            if ranked is None:
                return
            bought[0] += 1
            cpos = ranked.index(n)
            call = {li: [int(pos_ > cpos), 1] for pos_, li in enumerate(ranked)
                    if li != n}
            add(is_a, call)

        await asyncio.gather(*(buy(*x) for x in needs))
        async with lock:
            if comp:
                placed[k] = {str(li): v for li, v in comp.items()}
            done[0] += 1
            if done[0] % 100 == 0:
                json.dump(placed, open(PLACE_V2, "w"))
                print(f"  {done[0]}/{len(todo)} jokes ({bought[0]} calls bought)",
                      flush=True)

    cap = int(os.environ.get("MAX_JOKES", "0"))
    batch = todo[:cap] if cap else todo
    await asyncio.gather(*(one(k) for k in batch))
    json.dump(placed, open(PLACE_V2, "w"))
    print(f"done: {len(placed)} cached, {bought[0]} calls bought this run",
          flush=True)


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "board":
        board()
    else:
        asyncio.run({"heats": heats, "ladders": ladders_stage, "gate": gate,
                     "musegen": musegen, "judge": judge, "topup": topup}[stage]())
