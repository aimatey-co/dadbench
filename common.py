"""Shared pieces: Inkling joke sampling + text extraction."""

from dotenv import load_dotenv

load_dotenv()

import tinker
from tinker_cookbook import model_info
from tinker_cookbook.renderers import get_renderer
from tinker_cookbook.tokenizer_utils import get_tokenizer

POLICY_MODEL = "thinkingmachines/Inkling"

SYSTEM_PROMPT = (
    "You are a master of dad jokes. When given a topic, reply with exactly one "
    "dad joke about that topic. The joke must be ORIGINAL — invented by you, "
    "not a well-known existing joke. No preamble, no explanation."
)


def joke_messages(topic: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Topic: {topic}"},
    ]


def get_policy_renderer():
    tokenizer = get_tokenizer(POLICY_MODEL)
    return get_renderer(
        model_info.get_recommended_renderer_name(POLICY_MODEL), tokenizer
    )


def message_text(message) -> str:
    """Extract final visible text from a parsed response (skips thinking blocks)."""
    content = message["content"] if isinstance(message, dict) else message.content
    if isinstance(content, str):
        return content.strip()
    parts = [
        block["text"]
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    return "\n".join(parts).strip()


def make_sampling_params(renderer, max_tokens: int = 1100) -> tinker.SamplingParams:
    return tinker.SamplingParams(
        max_tokens=max_tokens,
        temperature=0.9,
        stop=renderer.get_stop_sequences(),
    )
