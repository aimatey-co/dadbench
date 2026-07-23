"""E1: definitive effort experiment generation (Entry 51).
11 new cells: base/r5 x {0.2,0.5,0.7,0.99}, R6 x {0.2,0.5,0.7}.
150 fresh jokes per cell (slots 10-12 to keep cache keys distinct)."""
import asyncio, json
from dotenv import load_dotenv
load_dotenv()
import tinker
from common import POLICY_MODEL, get_policy_renderer, joke_messages, message_text
from dadbench_p7 import p7_prompts, GEN_CACHE

MODELS = {
    "OURS:R6": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "OURS:r5": "tinker://YOUR-TINKER-CHECKPOINT/sampler_weights/final",
    "inkling-base": None,
}
CELLS = [(m, e) for m in MODELS for e in (0.2, 0.5, 0.7, 0.99)
         if not (m == "OURS:R6" and e == 0.99)]  # R6@0.99 full-protocol row exists

async def main():
    rows = json.load(open(GEN_CACHE))
    have = {(r["model"], r.get("effort"), r["track"], r["pid"], r["slot"]) for r in rows}
    r = get_policy_renderer()
    params = tinker.SamplingParams(max_tokens=3000, temperature=0.9,
                                   stop=r.get_stop_sequences())
    svc = tinker.ServiceClient()
    clients = {}
    for m, ck in MODELS.items():
        clients[m] = await (svc.create_sampling_client_async(model_path=ck) if ck
                            else svc.create_sampling_client_async(base_model=POLICY_MODEL))
    sem = asyncio.Semaphore(8)
    done = [0]

    async def one(m, e, track, pid, text):
        async with sem:
            prompt = r.build_generation_prompt(joke_messages(text), effort=e)
            resp = await clients[m].sample_async(prompt=prompt, num_samples=3,
                                                 sampling_params=params)
        for i, seq in enumerate(resp.sequences):
            joke = message_text(r.parse_response(seq.tokens)[0]).strip()
            rows.append({"model": m, "track": track, "pid": pid, "slot": 10 + i,
                         "effort": e, "joke": joke,
                         "completion_tokens": len(seq.tokens)})
        done[0] += 1
        if done[0] % 50 == 0:
            json.dump(rows, open(GEN_CACHE, "w"), indent=1)
            print(f"  {done[0]} prompt-cells done", flush=True)

    tasks = [one(m, e, t, p, x) for m, e in CELLS for t, p, x in p7_prompts()
             if (m, e, t, p, 10) not in have]
    print(f"E1: {len(tasks)} prompt-cells to generate ({len(CELLS)} cells)", flush=True)
    await asyncio.gather(*tasks)
    json.dump(rows, open(GEN_CACHE, "w"), indent=1)
    n = sum(1 for x in rows if x.get("slot", 0) >= 10)
    print(f"done: {n} E1 jokes", flush=True)

asyncio.run(main())
