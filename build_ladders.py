"""Anchor-ladder instrument v1.

A: freeze per-prompt ladders — 8 rungs spanning the P6 deep-judged value range,
   frontier jokes + the canon heat-anchor only (OURS/base ineligible).
B: canon infusion — topic-matched corpus jokes valued by one panel round,
   strong ones added as extra rungs (up to 10 rungs/ladder).
C: validation gate: (1) test-retest placements, (2) blind ladder-integrity,
   (3) out-of-sample reconstruction on the R6 corpus.
Scoring rule: candidate inserted into ladder; score = interpolation between
neighboring rungs' frozen global values.
"""
import asyncio, collections, json, pathlib, statistics
from dotenv import load_dotenv
load_dotenv
import dadbench_v2
from dadbench_v2 import neutral_rank
from dadbench_p6 import resolve_judges
from topics import CANON_ANCHORS

dadbench_v2.NEUTRAL_PROMPT = """Here are {n} dad jokes. Rank them from best to worst on ONE question:
which would a real dad be proudest to inflict on his family?

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""

TOPIC_KEY = {
 'giraffes':'giraffe','coffee':'coffee','calendars':'calendar','escalators':'escalator',
 'printers':'printer','seagulls':'seagull','avocados':'avocado','octopuses':'octopus',
 'mattresses':'mattress','snowmen':'snowman','trampolines':'trampolin','harmonicas':'harmonica',
 'submarines':'submarine','mailboxes':'mailbox','dishwashers':'dishwasher','flamingos':'flamingo',
 'lighthouses':'lighthouse','parking meters':'parking','wifi routers':'router','garden hoses':'hose',
 'plate tectonics':'tectonic','solipsism':'solipsis','escrow accounts':'escrow',
 "Robert's Rules of Order":'rules of order','non-Newtonian fluids':'newtonian',
 'actuarial life tables':'actuar','maritime salvage law':'salvage','the Oxford comma':'comma',
}
OURS = {'OURS:r4', 'OURS:r5', 'inkling-base'}


def build_base_ladders():
    jokes = json.load(open('results/dadbench_p6_gen_matched.json'))
    ranks = [r for r in json.load(open('results/dadbench_p6_rankings.json')) if r.get('order')]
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
            if k[0] == track and k[1] == pid and k[3] not in OURS:
                t = jtext.get(k, '')
                if t and len(t.split()) <= 80 and '<|' not in t:
                    pool.append({'value': round(statistics.mean(v), 4), 'joke': t,
                                 'source': k[3]})
        pool.sort(key=lambda x: x['value'])
        # 8 rungs spanning the range by target percentiles
        targets = [0.05, 0.20, 0.35, 0.50, 0.62, 0.75, 0.87, 0.97]
        rungs, used = [], set()
        for t in targets:
            idx = min(range(len(pool)),
                      key=lambda i: abs(i / (len(pool) - 1) - t) + (10 if i in used else 0))
            used.add(idx)
            rungs.append(pool[idx])
        # canon heat-anchor as fixed rung with its measured value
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


def ladder_promptset(rungs, candidate):
    return [r['joke'] for r in rungs] + [candidate]


def interp_score(rungs, cand_pos, order):
    """order: indices best-first over rungs+candidate; return interpolated value."""
    n = len(rungs)
    ranked_vals = []
    for li in order:
        ranked_vals.append(None if li == n else rungs[li]['value'])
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


async def place(judges, sem, rungs, candidate, seed, passes=1):
    vals = []
    for jn, jm in judges.items():
        for p in range(passes):
            lineup = ladder_promptset(rungs, candidate)
            async with sem:
                ranked = await neutral_rank(jm, lineup, (seed + hash((jn, p))) & 0xFFFF)
            if ranked is None:
                continue
            v = interp_score(rungs, len(rungs), ranked)
            if v is not None:
                vals.append(v)
    return vals


async def main():
    judges = resolve_judges()
    print('panel:', judges, flush=True)
    sem = asyncio.Semaphore(9)
    ladders = build_base_ladders()
    print(f'base ladders: {len(ladders)} (9 rungs each)', flush=True)

    # B: canon infusion — value candidates, add if they extend/enrich
    cands = canon_candidates()
    n_added = 0
    async def infuse(pid, texts):
        nonlocal n_added
        key = f"topics|{pid}"
        if key not in ladders:
            return
        for t in texts:
            vals = await place(judges, sem, ladders[key], t, hash((pid, t)))
            if len(vals) >= 2 and statistics.pstdev(vals) < 0.18:
                v = round(statistics.mean(vals), 4)
                ladders[key].append({'value': v, 'joke': t, 'source': 'canon-corpus'})
                n_added += 1
        ladders[key].sort(key=lambda x: x['value'])
        ladders[key] = ladders[key][:10] if len(ladders[key]) <= 10 else \
            [ladders[key][0]] + ladders[key][1:-1][:8] + [ladders[key][-1]]
    await asyncio.gather(*(infuse(pid, ts) for pid, ts in cands.items()))
    print(f'canon rungs added: {n_added}', flush=True)
    json.dump(ladders, open('results/ladders_v1.json', 'w'), indent=1)

    # C: validation gate
    r6 = [r for r in json.load(open('results/r6sup_gen.json'))
          if r['joke'] and len(r['joke'].split()) <= 80 and '<|' not in r['joke']]
    # (1)+(3): place all R6 jokes once per judge; re-place a 60-joke sample a second time
    scores = {}
    async def score_r6(row, passes):
        key = f"{row['track']}|{row['pid']}"
        if key not in ladders:
            return
        vals = await place(judges, sem, ladders[key], row['joke'],
                           hash((row['pid'], row['slot'], 'v1')), passes=passes)
        if vals:
            scores[(row['track'], row['pid'], row['slot'])] = vals
    await asyncio.gather(*(score_r6(r, 1) for r in r6))
    retest_sample = r6[::max(1, len(r6) // 60)][:60]
    retest = {}
    async def rescore(row):
        key = f"{row['track']}|{row['pid']}"
        vals = await place(judges, sem, ladders[key], row['joke'],
                           hash((row['pid'], row['slot'], 'v2')), passes=1)
        if vals:
            retest[(row['track'], row['pid'], row['slot'])] = vals
    await asyncio.gather(*(rescore(r) for r in retest_sample))

    # (2) ladder integrity: judges blind-reorder rung sets (sample 20 ladders)
    integ = []
    async def integrity(key):
        rungs = ladders[key]
        lineup = [r['joke'] for r in rungs]
        async with sem:
            ranked = await neutral_rank(list(judges.values())[hash(key) % 3],
                                        lineup, hash((key, 'integ')) & 0xFFFF)
        if ranked is None:
            return
        true_order = list(range(len(rungs) - 1, -1, -1))  # best first = highest value first
        got = ranked
        n = len(rungs)
        pairs_ok = sum(1 for a in range(n) for b in range(a + 1, n)
                       if (true_order.index(got[a]) < true_order.index(got[b])) ==
                          (got.index(got[a]) < got.index(got[b])))
        # simpler: spearman between got order and value order
        val_rank = {i: n - 1 - i for i in range(n)}  # index i has value-rank
        xs = [val_rank[li] for li in got]
        ys = list(range(n))
        mx, my = statistics.mean(xs), statistics.mean(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = (statistics.pstdev(xs) * statistics.pstdev(ys) * n) or 1
        integ.append(num / den)
    keys = sorted(ladders)[::max(1, len(ladders) // 20)][:20]
    await asyncio.gather(*(integrity(k) for k in keys))

    # gate numbers
    import math
    both = [(statistics.mean(scores[k]), statistics.mean(retest[k]))
            for k in retest if k in scores]
    def pearson(ps):
        xs = [a for a, _ in ps]; ys = [b for _, b in ps]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
        return num / den if den else float('nan')
    print(f"\nGATE 1 test-retest (n={len(both)}): r = {pearson(both):.3f}")
    print(f"GATE 2 ladder integrity (n={len(integ)} ladders): mean ρ = {statistics.mean(integ):.3f}")

    sup = json.load(open('results/r6sup_results.json'))
    # R6's supplement mean pct per track vs ladder mean per track (ordinal check across jokes not possible w/o pids; use overall + track means)
    ladder_all = [statistics.mean(v) for v in scores.values()]
    print(f"GATE 3 out-of-sample: R6 ladder mean = {statistics.mean(ladder_all):.3f} over {len(ladder_all)} jokes")
    per_track = collections.defaultdict(list)
    for (track, pid, slot), v in scores.items():
        per_track[track].append(statistics.mean(v))
    for t, v in sorted(per_track.items()):
        print(f"  {t:<11} ladder {statistics.mean(v):.3f} (n={len(v)})")
    json.dump({f"{k[0]}|{k[1]}|{k[2]}": v for k, v in scores.items()},
              open('results/r6_ladder_scores.json', 'w'), indent=1)
    print('\nwrote results/ladders_v1.json + results/r6_ladder_scores.json', flush=True)

asyncio.run(main())
