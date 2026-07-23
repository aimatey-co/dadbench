"""DadBench P7 — the inaugural ladder-native field run + effort sweep.

Spec: the research log (amended plan), pre-registration Entry 43. One run, two
experiments: (a) 12-row field board measured against frozen ladders_v1_1.json,
(b) effort-response curves for inkling-base / R5 / R6 at 0.2/0.5/0.9/0.99.

Phases (run in order; each gates the next per Entry 43):
  python dadbench_p7.py gate    # G0 hard replication gate + measured $/placement
  python dadbench_p7.py gen     # generation matrix (prompt-nesting fix live)
  python dadbench_p7.py judge   # ladder placements: 6x field rows, 3x sweep arms
  python dadbench_p7.py board   # board + curves + manipulation/attrition checks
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

import tinker

import dadbench_v2
from common import POLICY_MODEL, get_policy_renderer, joke_messages, message_text
from dadbench_p6 import OR_KEY, _or_call_matched, resolve_judges
from dadbench_v2 import neutral_rank
from dadbench_v5 import FRONTIER, prompts_by_track

# Judges get the exact question they were validated on (same override as
# ladder_v11 gate run — the certification transfers only if wording matches).
dadbench_v2.NEUTRAL_PROMPT = """Here are {n} dad jokes. Rank them from best to worst on ONE question:
which would a real dad be proudest to inflict on his family?

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""

TINKER_P7 = {
    "OURS:R6": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "OURS:r5": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "inkling-base": None,
}
FIELD_EFFORT = 0.9
SWEEP_EFFORTS = [0.2, 0.5, 0.99]
MAX_TOKENS = 3000          # Entry 43: 1100 would truncate high-effort thinking
GEN_CACHE = pathlib.Path("results/dadbench_p7_gen.json")
PLACE_CACHE = pathlib.Path("results/dadbench_p7_placements.json")
LADDERS = {k: v for k, v in json.load(open("results/ladders_v1_1.json")).items()}


def p7_prompts():
    """Entry 43 prompt fix: instruction text stripped from the topic slot;
    pids UNCHANGED so ladder keys stay stable."""
    out = []
    for track, pid, text in prompts_by_track():
        if track == "culture":
            text = text.replace("Tell me a dad joke about ", "")
        elif track == "comparison":
            text = text.replace("Tell me a dad joke ", "")
        out.append((track, pid, text))
    return out


def usable(joke: str) -> bool:
    return bool(joke) and len(joke.split()) <= 80 and "<|" not in joke


def crossing_score(rung_stats):
    """(value, wins, total) list -> value where win rate crosses 0.5.
    Verbatim from the certified ladder_v11 estimator."""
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


def credits_usage() -> float:
    req = urllib.request.Request("https://openrouter.ai/api/v1/credits",
                                 headers={"Authorization": f"Bearer {OR_KEY}"})
    return json.load(urllib.request.urlopen(req, timeout=30))["data"]["total_usage"]


async def place(judges, sem, lkey, joke, salt, passes):
    """Place one candidate against its frozen ladder. Returns
    {rung_idx: [winsA, totA, winsB, totB]} or None if no ladder."""
    rungs = LADDERS.get(lkey)
    if not rungs:
        return None
    lineup = [r["joke"] for r in rungs] + [joke]
    n = len(rungs)
    comp = collections.defaultdict(lambda: [0, 0, 0, 0])
    for jn, jm in judges.items():
        for p in range(passes):
            async with sem:
                ranked = await neutral_rank(jm, lineup, hash((lkey, jn, p, salt)) & 0xFFFF)
            if ranked is None:
                continue
            cpos = ranked.index(n)
            for pos, li in enumerate(ranked):
                if li == n:
                    continue
                slot_ = 0 if p == 0 else 2
                comp[li][slot_ + 0] += int(pos > cpos)
                comp[li][slot_ + 1] += 1
    return comp


def score_from_comp(lkey, comp, half=None):
    """half=None -> all passes; 0 -> pass-A only (3-placement curve points)."""
    vals = LADDERS[lkey]
    stats_ = []
    for li, (wa, ta, wb, tb) in comp.items():
        v = vals[int(li)]["value"]
        if half == 0:
            stats_.append((v, wa, ta))
        else:
            stats_.append((v, wa + wb, ta + tb))
    return crossing_score(stats_)


# ---------------------------------------------------------------- gate (G0)
async def gate():
    orig = json.load(open("results/r6_ladder_scores_v11.json"))
    rows = {(r["track"], r["pid"], r["slot"]): r["joke"]
            for r in json.load(open("results/r6sup_gen.json")) if usable(r["joke"])}
    keys = sorted(k for k in orig if tuple(k.split("|")[:2]) and
                  (k.split("|")[0], k.split("|")[1], int(k.split("|")[2])) in rows)
    sample = keys[:: max(1, len(keys) // 50)][:50]
    judges = resolve_judges()
    print("panel:", judges, flush=True)
    sem = asyncio.Semaphore(9)
    usage0 = credits_usage()

    async def one(k):
        t, pid, slot = k.split("|")[0], k.split("|")[1], int(k.split("|")[2])
        comp = await place(judges, sem, f"{t}|{pid}", rows[(t, pid, slot)], f"p7gate|{k}", 2)
        s = score_from_comp(f"{t}|{pid}", comp) if comp else None
        return k, s

    res = dict(await asyncio.gather(*(one(k) for k in sample)))
    usage1 = credits_usage()
    pairs = [(orig[k], res[k]) for k in sample if res.get(k) is not None]
    r = pearson(pairs)
    shift = statistics.mean(b - a for a, b in pairs)
    n_calls = len(sample) * 6
    rate = (usage1 - usage0) / n_calls
    out = {"n": len(pairs), "r": round(r, 3), "mean_shift": round(shift, 4),
           "usd_per_placement": round(rate, 5),
           "pass": bool(r >= 0.6 and abs(shift) <= 0.02)}
    json.dump(out, open("results/p7_gate.json", "w"), indent=1)
    print(f"\nG0 replication: r={r:.3f} (need >=0.6), mean shift={shift:+.4f} "
          f"(need |Δ|<=0.02) -> {'PASS' if out['pass'] else 'FAIL'}")
    field_calls = 12 * 50 * 3 * 6
    sweep_calls = 3 * 3 * 50 * 3
    print(f"measured rate: ${rate:.5f}/placement -> projected judge phase: "
          f"${rate * (field_calls + sweep_calls):.0f} "
          f"({field_calls} field + {sweep_calls} sweep calls)")


# ----------------------------------------------------------------- gen
async def gen():
    rows = json.load(open(GEN_CACHE)) if GEN_CACHE.exists() else []
    have = {(r["model"], r["track"], r["pid"], r["slot"], r.get("effort")) for r in rows}
    prompts = p7_prompts()
    lock = asyncio.Lock()

    async def note(row):
        async with lock:
            rows.append(row)
            if len(rows) % 100 == 0:
                json.dump(rows, open(GEN_CACHE, "w"), indent=1)
                print(f"  {len(rows)} generated", flush=True)

    or_sem = asyncio.Semaphore(10)

    async def or_one(m, track, pid, text, slot):
        try:
            async with or_sem:
                r = await asyncio.to_thread(_or_call_matched, FRONTIER[m], text)
            await note({"model": m, "track": track, "pid": pid, "slot": slot,
                        "effort": None, "joke": r.get("joke", ""),
                        "reasoning_tokens": r.get("reasoning_tokens", 0),
                        "completion_tokens": r.get("completion_tokens", 0)})
        except Exception:
            await note({"model": m, "track": track, "pid": pid, "slot": slot,
                        "effort": None, "joke": ""})

    renderer = get_policy_renderer()
    params = tinker.SamplingParams(max_tokens=MAX_TOKENS, temperature=0.9,
                                   stop=renderer.get_stop_sequences())
    service = tinker.ServiceClient()
    tk_clients = {}
    for label, ckpt in TINKER_P7.items():
        tk_clients[label] = await (
            service.create_sampling_client_async(model_path=ckpt) if ckpt
            else service.create_sampling_client_async(base_model=POLICY_MODEL))
    tk_sem = asyncio.Semaphore(8)

    async def tk_group(m, track, pid, text, effort, slots):
        try:
            async with tk_sem:
                prompt = renderer.build_generation_prompt(joke_messages(text), effort=effort)
                resp = await tk_clients[m].sample_async(
                    prompt=prompt, num_samples=len(slots), sampling_params=params)
            for slot, seq in zip(slots, resp.sequences):
                joke = message_text(renderer.parse_response(seq.tokens)[0]).strip()
                await note({"model": m, "track": track, "pid": pid, "slot": slot,
                            "effort": effort, "joke": joke,
                            "completion_tokens": len(seq.tokens)})
        except Exception:
            for slot in slots:
                await note({"model": m, "track": track, "pid": pid, "slot": slot,
                            "effort": effort, "joke": ""})

    tasks = []
    for track, pid, text in prompts:
        for m in FRONTIER:
            for slot in range(3):
                if (m, track, pid, slot, None) not in have:
                    tasks.append(or_one(m, track, pid, text, slot))
        for m in TINKER_P7:
            slots = [s for s in range(3)
                     if (m, track, pid, s, FIELD_EFFORT) not in have]
            if slots:
                tasks.append(tk_group(m, track, pid, text, FIELD_EFFORT, slots))
            for e in SWEEP_EFFORTS:
                if (m, track, pid, 0, e) not in have:
                    tasks.append(tk_group(m, track, pid, text, e, [0]))
    print(f"{len(tasks)} generation tasks", flush=True)
    await asyncio.gather(*tasks)
    json.dump(rows, open(GEN_CACHE, "w"), indent=1)
    ok = sum(1 for r in rows if usable(r["joke"]))
    print(f"done: {len(rows)} rows, {ok} usable", flush=True)


# ----------------------------------------------------------------- judge
async def judge():
    rows = [r for r in json.load(open(GEN_CACHE)) if usable(r["joke"])]
    placed = json.load(open(PLACE_CACHE)) if PLACE_CACHE.exists() else {}
    judges = resolve_judges()
    print("panel:", judges, flush=True)
    sem = asyncio.Semaphore(16)
    lock = asyncio.Lock()
    done = [len(placed)]

    def rkey(r):
        return f"{r['model']}|{r['track']}|{r['pid']}|{r['slot']}|{r.get('effort')}"

    todo = [r for r in rows if rkey(r) not in placed]
    print(f"{len(todo)} jokes to place ({len(placed)} cached)", flush=True)

    async def one(r):
        is_field = r["model"] in FRONTIER or r.get("effort") == FIELD_EFFORT
        passes = 2 if is_field else 1
        comp = await place(judges, sem, f"{r['track']}|{r['pid']}", r["joke"],
                           f"p7|{rkey(r)}", passes)
        async with lock:
            if comp is not None:
                placed[rkey(r)] = {str(k): v for k, v in comp.items()}
            done[0] += 1
            if done[0] % 200 == 0:
                json.dump(placed, open(PLACE_CACHE, "w"))
                print(f"  placed {done[0]}/{len(rows)}", flush=True)

    await asyncio.gather(*(one(r) for r in todo))
    json.dump(placed, open(PLACE_CACHE, "w"))
    print(f"done: {len(placed)} placements stored", flush=True)


# ----------------------------------------------------------------- board
def board():
    rows = {f"{r['model']}|{r['track']}|{r['pid']}|{r['slot']}|{r.get('effort')}": r
            for r in json.load(open(GEN_CACHE))}
    placed = json.load(open(PLACE_CACHE))
    scores, curves, tokens = (collections.defaultdict(list) for _ in range(3))
    for k, comp in placed.items():
        r = rows[k]
        lkey = f"{r['track']}|{r['pid']}"
        comp = {int(li): v for li, v in comp.items()}
        s = score_from_comp(lkey, comp)
        if s is None:
            continue
        m, e = r["model"], r.get("effort")
        if m in FRONTIER or e == FIELD_EFFORT:
            scores[m].append(s)
        if m in TINKER_P7:
            # curve points all carry 3-placement noise: pass-A half for 0.9
            cs = score_from_comp(lkey, comp, half=0) if e == FIELD_EFFORT else s
            if cs is not None:
                curves[(m, e)].append(cs)
            tokens[(m, e)].append(r.get("completion_tokens", 0))

    def ci(vals, n=2000):
        import random as rnd
        r_ = rnd.Random(7)
        means = sorted(statistics.mean(r_.choices(vals, k=len(vals))) for _ in range(n))
        return means[int(0.025 * n)], means[int(0.975 * n)]

    out = {"board": [], "curves": {}, "tokens": {}, "attrition": {}}
    print("\n=== P7 LADDER BOARD (permanent units) ===")
    for m, v in sorted(scores.items(), key=lambda kv: -statistics.mean(kv[1])):
        lo, hi = ci(v)
        out["board"].append({"model": m, "mean": round(statistics.mean(v), 3),
                             "ci": [round(lo, 3), round(hi, 3)], "n": len(v)})
        print(f"  {m:<18} {statistics.mean(v):.3f}  [{lo:.3f},{hi:.3f}]  n={len(v)}")
    print("\n=== EFFORT CURVES (3-placement points) ===")
    for m in TINKER_P7:
        pts = []
        for e in sorted(SWEEP_EFFORTS + [FIELD_EFFORT]):
            v = curves.get((m, e), [])
            t = tokens.get((m, e), [])
            if v:
                pts.append({"effort": e, "mean": round(statistics.mean(v), 3),
                            "n": len(v), "mean_tokens": round(statistics.mean(t))})
        out["curves"][m] = pts
        print(f"  {m}: " + "  ".join(
            f"e{p['effort']}={p['mean']:.3f}(n={p['n']},tok={p['mean_tokens']})" for p in pts))
    gen_all = json.load(open(GEN_CACHE))
    for m in TINKER_P7:
        for e in sorted(SWEEP_EFFORTS + [FIELD_EFFORT]):
            arm = [r for r in gen_all if r["model"] == m and r.get("effort") == e]
            bad = sum(1 for r in arm if not usable(r["joke"]))
            if arm:
                out["attrition"][f"{m}|{e}"] = {"n": len(arm), "filtered": bad}
    json.dump(out, open("results/p7_board.json", "w"), indent=1)
    print("\nwrote results/p7_board.json")


if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "gate"
    if phase == "board":
        board()
    else:
        asyncio.run({"gate": gate, "gen": gen, "judge": judge}[phase]())
