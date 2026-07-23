"""GRPO training: teach Inkling to write rubric-perfect dad jokes.

The reward is the 100-point rubric score from grader.py, normalized to 0-1.
Truncated/empty completions, disqualified jokes → 0. Recognized canon jokes
keep 30% (originality penalty).

Smoke run:  python train_rl.py --steps 3
Short run:  python train_rl.py --steps 50
"""

import argparse
import os
import asyncio
import random
import re
from dataclasses import dataclass
from functools import partial

from dotenv import load_dotenv

load_dotenv()

import chz
import tinker
from tinker_cookbook import model_info
from tinker_cookbook.rl.problem_env import ProblemGroupBuilder
from tinker_cookbook.rl.train import Config, main as train_main
from tinker_cookbook.rl.types import Env, RLDataset, RLDatasetBuilder, StepResult

from common import POLICY_MODEL, get_policy_renderer, joke_messages
from grader import JokeGrader, rank_holistic
from topics import CANON_ANCHORS, TRAIN_TOPICS

MAX_SAMPLE_TOKENS = 1100
# Round-3 reward: gate * (RANK_WEIGHT * canon-anchored holistic rank + BREV_WEIGHT * brevity slope)
RANK_WEIGHT = 0.7
BREV_WEIGHT = 0.3


def brevity_score(words: int) -> float:
    """Continuous slope peaking at canon length (~8-16 words), zero by 32."""
    if words < 4:
        return 0.2
    if words <= 16:
        return 1.0
    if words >= 32:
        return 0.0
    return 1.0 - (words - 16) / 16.0

_grader: JokeGrader | None = None


def shared_grader() -> JokeGrader:
    global _grader
    if _grader is None:
        _grader = JokeGrader()
    return _grader


# R6 experiment: REWARD_MODE=dadscore2 swaps the entire reward
# for the DadScore-2 additive rubric — all scoring happens at group level since
# four items are sibling rankings. Default "r5" keeps the shipped reward.
REWARD_MODE = os.environ.get("REWARD_MODE", "r5")


class DadJokeEnv(Env):
    """Single-step episode: prompt with a topic, reward = rubric score / 100."""

    def __init__(self, topic: str, renderer):
        self.topic = topic
        self.renderer = renderer

    async def initial_observation(self):
        prompt = self.renderer.build_generation_prompt(joke_messages(self.topic))
        return prompt, self.renderer.get_stop_sequences()

    joke: str = ""   # stashed for group-level holistic ranking
    gate: float = 0.0  # 0 = DQ'd, 0.3 = known joke, 1 = clean; scales the rank reward too

    async def step(self, action, *, extra=None) -> StepResult:
        message, _ = self.renderer.parse_response(action)
        content = message["content"] if isinstance(message, dict) else message.content
        if isinstance(content, str):
            joke = content.strip()
        else:
            joke = "\n".join(
                b["text"] for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            ).strip()

        self.joke = joke
        if REWARD_MODE == "dadscore2":
            # R6: no per-joke judging here — DadScore-2 needs the whole group
            # (four items are sibling rankings). Reward arrives from
            # compute_group_rewards; this step only stashes and logs.
            words = len(joke.split())
            return StepResult(
                reward=0.0,
                episode_done=True,
                next_observation=tinker.ModelInput.from_ints([]),
                next_stop_condition=self.renderer.get_stop_sequences(),
                metrics={"words": words, "truncated": int(not joke)},
                logs={"topic": self.topic, "joke": joke or "<truncated>"},
            )
        if not joke:  # never finished thinking, or empty output
            self.gate = 0.0
            metrics = {"rubric_total": 0, "disqualified": 1, "truncated": 1, "known_joke": 0,
                       "words": 0, "brevity": 0.0}
            reward = 0.0
            logs = {"topic": self.topic, "joke": "<truncated>"}
        else:
            # Round-5 gates: DQ zeroes; originality via corpus fame (the judge's
            # familiarity flag is logged as a diagnostic but earns/costs nothing);
            # multiple punchlines halve everything (single-hit stays conjunctive)
            verdict = await shared_grader().grade(self.topic, joke)
            fame = canon_fame(joke)
            gate = 0.0 if verdict["disqualified"] else fame_gate(fame)
            pc = verdict.get("punchline_count", 1)
            single_hit = 1.0 if pc == 1 else (0.5 if pc >= 2 else 0.7)
            self.gate = gate * single_hit
            words = len(joke.split())
            brev = brevity_score(words)
            reward = self.gate * BREV_WEIGHT * brev  # rank part added in compute_group_rewards
            metrics = {
                "rubric_total": verdict["total"],  # legacy reference scale, not the reward
                "disqualified": int(verdict["disqualified"]),
                "truncated": 0,
                "known_joke": int(verdict.get("known_joke", False)),  # diagnostic only
                "canon_fame": fame,
                "fame_gated": int(fame >= 2),
                "words": words,
                "brevity": brev,
                "punchline_count": pc,
                "single_hit": single_hit,
            }
            for i in range(1, 21):
                metrics[f"item_{i:02d}"] = verdict["scores"].get(i, 0)
            logs = {"topic": self.topic, "joke": joke, "reason": verdict.get("reason", "")}

        return StepResult(
            reward=reward,
            episode_done=True,
            next_observation=tinker.ModelInput.from_ints([]),
            next_stop_condition=self.renderer.get_stop_sequences(),
            metrics=metrics,
            logs=logs,
        )


def _trigrams(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z']+", text.lower())
    return {tuple(words[i:i + 3]) for i in range(len(words) - 2)}


_CANON_ENTRIES: list | None = None


def canon_fame(joke: str) -> int:
    """How many independent sources contain a lexical match for this joke.

    Round-5 originality gate: replaces the judge's 'feels familiar' flag
    (measured 74% false-positive-heavy) with cross-source fame. Containment
    >= 0.3 of the candidate's trigrams; fame = distinct matching sources.
    """
    global _CANON_ENTRIES
    if _CANON_ENTRIES is None:
        import json as _json
        raw = _json.load(open("results/canon_index.json"))
        _CANON_ENTRIES = [(r["source"], set(map(tuple, r["grams"]))) for r in raw]
    g = _trigrams(joke)
    if not g:
        return 0
    hits = set()
    for src, eg in _CANON_ENTRIES:
        if src not in hits and len(g & eg) / len(g) >= 0.3:
            hits.add(src)
    return len(hits)


def fame_gate(fame: int) -> float:
    if fame >= 2:
        return 0.3   # a greatest hit — invent something else
    if fame == 1:
        return 0.8   # appears once somewhere; mild nudge only
    return 1.0


@dataclass(frozen=True)
class DadJokeGroupBuilder(ProblemGroupBuilder):
    """Round-3 primary reward: canon-anchored holistic ranking. Each group of
    policy jokes is ranked TOGETHER WITH a canon classic on 'which would a real
    dad be proudest to inflict' (single-hit > stacked puns baked into the judge
    prompt). Reward scales with rank; out-ranking the classic is the target.
    Canon never enters a gradient — it's a yardstick, not data. The diversity
    penalty from round 2 is removed (it taxed the genre's format); within-group
    similarity is still logged as a passive metric."""

    topic: str = ""

    async def compute_group_rewards(self, trajectory_group, env_group):
        jokes = [getattr(env, "joke", "") for env in env_group]

        if REWARD_MODE == "dadscore2":
            # R6: the whole reward is the DadScore-2 total, normalized /100.
            # Negative totals pass through — GRPO centers within-group anyway.
            import dadscore2
            n = len(jokes)
            rewards = [0.0] * n
            metrics: list[dict] = [{} for _ in range(n)]
            valid = [i for i, j in enumerate(jokes) if j and len(j.split()) <= 80]
            if valid:
                scored = await dadscore2.score_group(
                    self.topic, [jokes[i] for i in valid])
                for vi, i in enumerate(valid):
                    r = scored[vi]
                    rewards[i] = r["total"] / 100.0
                    metrics[i]["ds2_total"] = r["total"]
                    metrics[i]["ds2_gate"] = r["gate"]
                    for k, v in r["items"].items():
                        metrics[i][f"ds2_{k}"] = v
            for i in range(n):
                if i not in valid:
                    metrics[i]["ds2_invalid"] = 1
            return [(rewards[i], metrics[i]) for i in range(n)]

        gates = [getattr(env, "gate", 0.0) for env in env_group]
        n = len(jokes)
        bonuses = [0.0] * n
        metrics = [{} for _ in range(n)]

        # only rank jokes that can earn reward and are actually joke-sized —
        # DQ'd truncation dumps (800-word thinking spills) pollute the lineup
        valid = [
            i for i, j in enumerate(jokes)
            if j and gates[i] > 0 and len(j.split()) <= 60
        ]
        if len(valid) >= 2:
            anchor = CANON_ANCHORS[sum(ord(c) for c in self.topic) % len(CANON_ANCHORS)]
            lineup = [jokes[i] for i in valid] + [anchor]
            ranked = await rank_holistic(shared_grader(), lineup)
            if ranked is not None:
                anchor_pos = ranked.index(len(lineup) - 1)
                m = len(lineup)
                for pos, li in enumerate(ranked):
                    if li == len(lineup) - 1:
                        continue  # the canon anchor earns nothing — it's not ours
                    i = valid[li]
                    rank_score = 1 - pos / (m - 1)
                    bonuses[i] = gates[i] * RANK_WEIGHT * rank_score
                    metrics[i]["rank_score"] = rank_score
                    metrics[i]["beat_canon"] = int(pos < anchor_pos)
            else:
                for i in valid:
                    metrics[i]["rank_failed"] = 1

        # passive template-watch metric (no penalty — round 2 showed a surface
        # similarity tax punishes the genre's format conventions)
        grams = [_trigrams(j) for j in jokes]
        for i in valid:
            sims = [
                len(grams[i] & grams[k]) / len(grams[i] | grams[k])
                for k in valid if k != i and (grams[i] or grams[k])
            ]
            metrics[i]["max_group_sim"] = max(sims, default=0.0)

        return [(bonuses[i], metrics[i]) for i in range(n)]


class DadJokeDataset(RLDataset):
    def __init__(self, topics, num_steps: int, groups_per_batch: int, group_size: int, renderer):
        self.topics = list(topics)
        random.Random(0).shuffle(self.topics)
        self.num_steps = num_steps
        self.groups_per_batch = groups_per_batch
        self.group_size = group_size
        self.renderer = renderer

    def get_batch(self, index: int):
        start = (index * self.groups_per_batch) % len(self.topics)
        batch_topics = [
            self.topics[(start + i) % len(self.topics)]
            for i in range(self.groups_per_batch)
        ]
        return [
            DadJokeGroupBuilder(
                env_thunk=partial(DadJokeEnv, topic, self.renderer),
                num_envs=self.group_size,
                dataset_name="dadjokes",
                topic=topic,
            )
            for topic in batch_topics
        ]

    def __len__(self) -> int:
        return self.num_steps


@chz.chz
class DadJokeDatasetBuilder(RLDatasetBuilder):
    num_steps: int
    groups_per_batch: int
    group_size: int

    async def __call__(self):
        dataset = DadJokeDataset(
            TRAIN_TOPICS,
            num_steps=self.num_steps,
            groups_per_batch=self.groups_per_batch,
            group_size=self.group_size,
            renderer=get_policy_renderer(),
        )
        return dataset, None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, default=3)
    parser.add_argument("--groups-per-batch", type=int, default=8)
    parser.add_argument("--group-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=4e-5)
    parser.add_argument("--run-name", default="default",
                        help="log dir name; reusing a name resumes that run")
    args = parser.parse_args()

    est = args.steps * args.groups_per_batch * args.group_size
    print(f"{args.steps} steps x {args.groups_per_batch} topics x {args.group_size} samples "
          f"= {est} rollouts, roughly ${est * 0.011:.2f}")

    config = Config(
        model_name=POLICY_MODEL,
        renderer_name=model_info.get_recommended_renderer_name(POLICY_MODEL),
        dataset_builder=DadJokeDatasetBuilder(
            num_steps=args.steps,
            groups_per_batch=args.groups_per_batch,
            group_size=args.group_size,
        ),
        recipe_name="dadbench_rl",
        learning_rate=args.lr,
        lora_rank=32,
        max_tokens=MAX_SAMPLE_TOKENS,
        log_path=f"./run_logs/{args.run_name}",
        eval_every=0,
        save_every=10,
    )
    asyncio.run(train_main(config))
