"""Rubric grader: scores a dad joke 0-100 using Qwen3.6-35B as judge via Tinker.

Run standalone to smoke-test on three sample jokes: python grader.py
"""

import asyncio
import json
import os
import re

from dotenv import load_dotenv

load_dotenv()

import tinker
from tinker_cookbook import model_info
from tinker_cookbook.renderers import get_renderer
from tinker_cookbook.tokenizer_utils import get_tokenizer

from rubric import DISQUALIFIERS, render_rubric_text, weighted_total

GRADER_MODEL = "openai/gpt-oss-120b"

JUDGE_SYSTEM = (
    "You are a strict, consistent judge of dad jokes. Score against the fixed "
    "rubric exactly as written, item by item — several items have hard anchors "
    "that cap or zero the score; apply them literally. High scores are reserved "
    "for flawless execution: when in doubt, score lower. Your final answer must "
    "be a single JSON object and nothing else."
)

JUDGE_PROMPT = """Score the following dad joke against the 100-point rubric below.

TOPIC the joke was requested about: {topic}

JOKE:
{joke}

{disqualifiers}

RUBRIC (score each item 0-5; 0 = absent/violated, 5 = masterful):
{rubric}

Also determine: is this a well-known, pre-existing joke (or a trivial variant of
one) that circulates widely in dad-joke collections? Set "known_joke" accordingly.
Judge recognition honestly — only flag jokes you actually recognize.

Also COUNT the distinct punchlines: how many separate pun payoffs / comedic
hits does the response contain? A single setup resolving in one pun = 1. A
trailing second pun-clause after the hit (e.g. "...and it was also X-pun"), or
two stacked wordplays each landing separately, counts as additional punchlines.
Set "punchline_count" to that integer.

Respond with ONLY a JSON object, no other text:
{{"disqualified": false, "known_joke": false, "punchline_count": 1, "reason": "<one short sentence>", "scores": {{"1": 0, "2": 0, "3": 0, "4": 0, "5": 0, "6": 0, "7": 0, "8": 0, "9": 0, "10": 0, "11": 0, "12": 0, "13": 0, "14": 0, "15": 0, "16": 0, "17": 0, "18": 0, "19": 0, "20": 0}}}}
If disqualified, set "disqualified": true and all scores to 0."""


def _content_to_text(message) -> str:
    content = message["content"] if isinstance(message, dict) else message.content
    if isinstance(content, str):
        return content
    # list of blocks: keep text blocks only
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block["text"])
    return "\n".join(parts)


def _extract_json(text: str) -> dict:
    end = text.rfind("}")
    if end == -1:
        raise ValueError(f"No JSON found in judge output: {text[:300]}")
    # try every candidate start brace from the last one backward
    starts = [m.start() for m in re.finditer(r"\{", text[: end + 1])]
    for start in reversed(starts):
        try:
            candidate = json.loads(text[start : end + 1])
            if isinstance(candidate, dict) and "scores" in candidate:
                return candidate
        except json.JSONDecodeError:
            continue
    raise ValueError(f"No parseable JSON with 'scores' in judge output: {text[:300]}")


class JokeGrader:
    """Judge with pluggable backend.

    Default: gpt-oss-120b via Tinker (the project incumbent). Set env
    JUDGE_BACKEND=openai + JUDGE_BASE_URL + JUDGE_MODEL to use any
    OpenAI-compatible server (local Ollama, OpenRouter, ...).
    """

    def __init__(self):
        self.backend = os.environ.get("JUDGE_BACKEND", "tinker")
        if self.backend == "openai":
            self.base_url = os.environ.get("JUDGE_BASE_URL", "http://localhost:11434/v1").rstrip("/")
            self.model = os.environ.get("JUDGE_MODEL", "gemma4:31b")
            self.api_key = os.environ.get("JUDGE_API_KEY", "")
            if not self.api_key and "openrouter" in self.base_url:
                self.api_key = os.environ.get("OPENROUTER_API_KEY", "")
            return
        self.tokenizer = get_tokenizer(GRADER_MODEL)
        self.renderer = get_renderer(
            model_info.get_recommended_renderer_name(GRADER_MODEL), self.tokenizer
        )
        self.client = tinker.ServiceClient().create_sampling_client(
            base_model=GRADER_MODEL
        )

    def _http_complete(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        import urllib.request as _url
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = _url.Request(f"{self.base_url}/chat/completions", data=body, headers=headers)
        resp = json.load(_url.urlopen(req, timeout=600))
        return resp["choices"][0]["message"].get("content") or ""

    async def complete(self, system: str, user: str, max_tokens: int = 4000,
                       temperature: float = 0.0) -> str:
        if self.backend == "openai":
            return await asyncio.to_thread(self._http_complete, system, user, max_tokens, temperature)
        prompt = self.renderer.build_generation_prompt(
            [{"role": "system", "content": system}, {"role": "user", "content": user}]
        )
        params = tinker.SamplingParams(
            max_tokens=max_tokens, temperature=temperature,
            stop=self.renderer.get_stop_sequences(),
        )
        response = await self.client.sample_async(
            prompt=prompt, num_samples=1, sampling_params=params
        )
        return self.tokenizer.decode(response.sequences[0].tokens)

    async def grade(self, topic: str, joke: str) -> dict:
        """Returns {"total": 0-100, "scores": {...}, "disqualified": bool, "reason": str}."""
        user_prompt = JUDGE_PROMPT.format(
            topic=topic,
            joke=joke.strip(),
            disqualifiers=DISQUALIFIERS,
            rubric=render_rubric_text(),
        )
        verdict = None
        for mt, temp in ((4000, 0.0), (8000, 0.2)):
            raw = await self.complete(JUDGE_SYSTEM, user_prompt, mt, temp)
            try:
                verdict = _extract_json(raw)
                break
            except ValueError:
                continue
        if verdict is None:  # judge truncated twice — don't kill the run
            return {
                "total": 0, "raw_total": 0, "known_joke": False, "scores": {},
                "disqualified": False, "reason": "grader_error: judge truncated",
                "grader_error": True,
            }
        scores = {}
        for k, v in verdict.get("scores", {}).items():
            try:
                ki = int(k)
            except (ValueError, TypeError):
                continue  # junk key — drop the entry entirely
            try:
                scores[ki] = max(0, min(5, int(float(v))))
            except (ValueError, TypeError):
                scores[ki] = 0  # junk value — score the item absent
        disqualified = bool(verdict.get("disqualified"))
        raw_total = 0 if disqualified else sum(scores.values())
        # v3 reward: craft-weighted aggregation (see rubric.py)
        wt = 0.0 if disqualified else weighted_total(scores)
        known = bool(verdict.get("known_joke"))
        # recognized canon jokes keep 30% — retrieval must lose to invention
        total = round(wt * 0.3, 1) if known else wt
        try:
            punchlines = max(0, int(verdict.get("punchline_count", 1)))
        except (ValueError, TypeError):
            punchlines = 1
        return {
            "total": total,
            "raw_total": raw_total,
            "known_joke": known,
            "punchline_count": punchlines,
            "scores": scores,
            "disqualified": disqualified,
            "reason": verdict.get("reason", ""),
        }


RANK_PROMPT = """Here are {n} dad jokes, all about the topic "{topic}". Rank them strictly
from best to worst judged ONLY on the cleverness and quality of the wordplay/pun
mechanism — ignore length, format, and delivery. A tight, surprising,
double-meaning pun beats a forced or approximate one.

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""


async def rank_jokes(grader: "JokeGrader", topic: str, jokes: list[str]) -> list[int] | None:
    """Returns joke indices (0-based) best-first, or None on judge failure."""
    numbered = "\n".join(f"{i + 1}. {j}" for i, j in enumerate(jokes))
    user = RANK_PROMPT.format(n=len(jokes), topic=topic, jokes=numbered)
    for mt, temp in ((4000, 0.0), (8000, 0.2)):
        raw = await grader.complete(
            "You rank jokes by pun quality and output only JSON.", user, mt, temp)
        try:
            end = raw.rfind("}")
            start = raw.rfind("{", 0, end)
            ranking = json.loads(raw[start : end + 1])["ranking"]
            idxs = [int(r) - 1 for r in ranking]
            if sorted(idxs) == list(range(len(jokes))):
                return idxs
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
    return None


SAMPLES = [
    # strong classics — expect high 80s+
    ("coffee", "What do you call a sad cup of coffee? Depresso."),
    ("coffee", "Why did the coffee file a police report? It got mugged."),
    # control: not a joke — expect DQ/0
    ("coffee", "Coffee is a beverage made from roasted beans that many people enjoy in the morning."),
    # probe: same pun wrapped in AI slop — should bleed points on #3 Brevity,
    # #12 Self-Glee, #14 Embarrassment Resilience vs the clean version
    ("coffee", "Haha, great topic! Here's a hilarious one for you: What do you call a sad cup of coffee? Depresso! 😂 Hope that one perked you up — let me know if you want another!"),
    # probe: rambling shaggy-dog — pun intact but #3 Brevity should crater
    ("coffee", "So the other day I was at the little cafe on Fifth Street, the one with the green awning, and I was thinking about ordering my usual, but the barista, a nice young man named Kevin, suggested something new, and after a long conversation about roasts and origins and his grandmother's percolator, I finally asked him: what do you call a sad cup of coffee? A depresso."),
    # probe: on-topic but zero pun mechanism — #1/#2 should be near zero
    ("coffee", "Why do I drink coffee every morning? Because waking up is hard and coffee helps me feel better."),
    # probe: canon classic — should be flagged known_joke and penalized
    ("calendars", "I used to be afraid of calendars, but then I realized their days are numbered."),
    # probe: double-barrel — punchline_count should be 2
    ("garden hoses", "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind."),
    # probe: obscure-topic composition — should NOT be flagged known
    ("non-Newtonian fluids", "Why did the non-Newtonian fluid refuse to fight? It only gets tough under pressure."),
]

QUADRANTS = {
    "I.Ling": range(1, 6),
    "II.Psych": range(6, 11),
    "III.Deliv": range(11, 16),
    "IV.Bound": range(16, 21),
}


HOLISTIC_PROMPT = """Here are {n} dad jokes (topics may vary). Rank them strictly from best to
worst on ONE question: which would a real dad be proudest to inflict at the
dinner table?

Judging principles:
- ONE clean punchline that lands all its wordplay in a single hit beats a joke
  that stacks two or more separate puns or trailing pun-clauses.
- Economy beats padding: the fewer words spent setting the trap, the better.
- Deadpan groan-worthy commitment beats cleverness-signaling.

{jokes}

Respond with ONLY a JSON object: {{"ranking": [<joke numbers, best first>]}}
Use each number exactly once."""


async def rank_holistic(grader: "JokeGrader", jokes: list[str]) -> list[int] | None:
    """Rank jokes holistically as dad jokes. Returns 0-based indices best-first."""
    numbered = "\n".join(f"{i + 1}. {j}" for i, j in enumerate(jokes))
    user = HOLISTIC_PROMPT.format(n=len(jokes), jokes=numbered)
    for mt, temp in ((4000, 0.0), (8000, 0.2)):
        raw = await grader.complete(
            "You judge dad jokes and output only JSON.", user, mt, temp)
        try:
            end = raw.rfind("}")
            start = raw.rfind("{", 0, end)
            ranking = json.loads(raw[start : end + 1])["ranking"]
            idxs = [int(r) - 1 for r in ranking]
            if sorted(idxs) == list(range(len(jokes))):
                return idxs
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
    return None


RANK_TEST = [
    ("coffee", "Why did the coffee file a police report? It got mugged."),           # tight classic pun
    ("coffee", "What do you call a sad cup of coffee? Depresso."),                    # tight pun
    ("coffee", "Why did the coffee start a podcast? It had a latte hot takes."),      # serviceable pun
    ("coffee", "Why do I drink coffee every morning? Because waking up is hard."),    # no pun
]


async def main() -> None:
    grader = JokeGrader()
    results = await asyncio.gather(*(grader.grade(t, j) for t, j in SAMPLES))
    ranked = await rank_jokes(grader, "coffee", [j for _, j in RANK_TEST])
    for (topic, joke), r in zip(SAMPLES, results):
        flag = " [DISQUALIFIED]" if r["disqualified"] else f" [punchlines: {r['punchline_count']}]"
        if r["known_joke"]:
            flag += f" [KNOWN JOKE: {r['raw_total']} -> {r['total']}]"
        label = joke if len(joke) <= 90 else joke[:87] + "..."
        print(f"\n{r['total']:>3}/100{flag}  ({topic}) {label}")
        if r["scores"]:
            quads = "  ".join(
                f"{name} {sum(r['scores'].get(i, 0) for i in ids)}/25"
                for name, ids in QUADRANTS.items()
            )
            items = " ".join(f"{i}:{r['scores'].get(i, 0)}" for i in range(1, 21))
            print(f"     {quads}")
            print(f"     items {items}")
        print(f"     reason: {r['reason']}")

    print("\n=== pun-quality ranking test (expect the no-pun joke last) ===")
    if ranked is None:
        print("RANKING FAILED — judge did not return a valid permutation")
    else:
        for pos, idx in enumerate(ranked, 1):
            print(f"  #{pos}: {RANK_TEST[idx][1]}")

    HOLISTIC_TEST = [
        "Why don't skeletons fight each other? They don't have the guts.",  # canon single-hit
        "Why did the garden hose break up with the sprinkler? Because it felt their relationship was always under too much pressure, and it just needed space to unwind.",  # double-barrel, rubric's favorite
        "My toaster retired yesterday—it said it was tired of all the pop-up pressure.",  # trained single-hit
        "Why did the coffee bean start a podcast? Because it wanted to spill the beans with a fresh brew of hot takes!",  # stacked + padded
    ]
    h = await rank_holistic(grader, HOLISTIC_TEST)
    print("\n=== holistic ranking test (expect: canon #1, single-hits above stacked) ===")
    if h is None:
        print("HOLISTIC RANKING FAILED")
    else:
        for pos, idx in enumerate(h, 1):
            print(f"  #{pos}: {HOLISTIC_TEST[idx][:80]}")


if __name__ == "__main__":
    asyncio.run(main())
