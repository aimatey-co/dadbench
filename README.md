# DadBench

**RL-training a 1-trillion-parameter model to tell dad jokes — and what it actually learned.**

DadBench is a solo research project that used GRPO on [Thinking Machines' Tinker](https://thinkingmachines.ai) to fine-tune [**Inkling**](https://huggingface.co/thinkingmachines/Inkling) (975B-parameter MoE, 41B active) into **PunTune**, a dad-joke model — then built a benchmark rigorous enough to measure whether it worked.

The jokes aren't the result that matters. The finding is: **outcome-only RL didn't teach the model new wit — it taught the model to pick one answer and stop.** Base Inkling brainstorms brilliantly and fails at the commit (rambling into truncation); PunTune reaches the same punchlines at a fraction of the tokens. The project is really a study in **measuring a subjective objective without getting Goodharted** — and a catalogue of the ways the reward, the benchmark, and the judges each fought back.

- 📝 **Write-up + live arena:** <https://aimatey.co/dadbench/>
- 🤖 **Model (LoRA adapter):** [`aimatey/PunTune-0.6`](https://huggingface.co/aimatey/PunTune-0.6) · [`aimatey/PunTune-0.5`](https://huggingface.co/aimatey/PunTune-0.5)
- 📊 **Benchmark dataset:** [`aimatey/dadbench`](https://huggingface.co/datasets/aimatey/dadbench)

## What's here

| Path | What it is |
|---|---|
| `train_rl.py` | The GRPO training loop (reward → policy update) |
| `dadscore2.py`, `rubric.py`, `grader.py` | The reward: the rubric-based scorer and its LLM judge |
| `topics.py`, `common.py` | Prompt topics + shared Inkling sampling helpers |
| `dadbench_p7.py`, `p7clean.py`, `build_ladders.py` | The benchmark: the frozen-ladder tournament and its permanent-unit instrument |
| `dadbench.py`, `dadbench_v2.py`, `dadbench_v5.py`, `dadbench_p6.py` | Earlier-round modules the final scripts import as shared libraries |
| `judge_tryouts.py`, `judge_exam_p7.py` | Judge selection + the reasoning-parity exam |
| `e1_gen.py` | The definitive thinking-effort sweep |
| `build_canon_index.py`, `build_bank.py`, `context_articles.json` | Canon corpus, arena round bank, and long-context track inputs |
| `arena_api/` | The live arena's FastAPI backend (blind live generation + vote recording) |
| `results/` | Canonical results: the board, frozen ladder, judge exams, human-ratings ledger, and joke galleries |

## The model — PunTune

- **Base:** `thinkingmachines/Inkling` (Apache-2.0). PunTune redistributes only the **rank-32 LoRA adapter**; the base weights are not included here.
- **Method:** GRPO (policy-gradient) via `tinker-cookbook`, ~$200 of training across seven reward designs, at thinking-effort 0.9.
- **Checkpoints:** PunTune 0.5 (reward round R5) and PunTune 0.6 (R6, the pre-registered "reader's-objection" rubric).
- **What training bought:** reliability and economy — measured on the frozen ladder, a modest effort-matched lift over base Inkling, achieved on ~a quarter of the tokens. Not new humor.

## The benchmark

- **50 prompts** across four tracks (plain topics, cultural references, comparisons, long-context news articles).
- A **frozen ladder** of permanent-unit rungs, so adding a model or a new checkpoint never moves anyone else's score.
- Every joke placed in **9 blind, order-randomized panel rankings**; scores are a Bradley–Terry fit.
- A **reasoning-parity judge panel** (the whole point of the project is that judges are gameable — the panel is the hard-won result of firing several judges that weren't).

## A few findings

- **The saturation law:** in group-relative RL, any reward criterion that *every* sampled sibling satisfies collapses to zero within-group variance and becomes invisible — big rubrics quietly reduce themselves to their one discriminating signal.
- **Compute parity matters:** uncontrolled provider defaults let one contestant think with ~16,000 tokens/joke and another with ~1,000. Under an equal thinking-effort ceiling the board reorders — and no API parameter can make a model *want* to think.
- **The reward is a Goodhart machine.** This is a feature for anyone studying reward-model robustness: the failure modes are documented, not hidden.

## Reproduce

```bash
pip install -r requirements.txt   # Tinker stack + API clients; see NOTICE for base-model attribution
cp .env.example .env              # add TINKER / OPENROUTER / (optional) OPENAI, ANTHROPIC keys
```

Training and evaluation are driven by the scripts above; the arena backend runs from `arena_api/` (see its Dockerfile).

## License

Apache License 2.0 — see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE). PunTune derives from Inkling (Thinking Machines), also Apache-2.0.
