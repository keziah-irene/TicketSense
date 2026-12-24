"""/ask: answer employee questions from it_policy.txt only.

The whole policy goes into the system prompt (no RAG: it is short). Earlier turns
are trimmed to a limit, and the input size is estimated before each call.
"""

import math
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.llm_client import ChatModel
from app.models import AskResponse, ChatTurn

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
PROMPT_VERSION = "ask_v1"
MAX_TOKENS = 400
# Rough budget for everything sent (system prompt + history + question).
MAX_INPUT_TOKENS = 6000
# Measured on this model: the /ask prompt is 4,530 characters and 1,605 real input
# tokens, about 2.8 characters per token. (The common "4 characters" rule underestimated
# by about 30%.)
CHARS_PER_TOKEN = 2.8
NOT_COVERED_PHRASE = "the policy does not cover this"
REFUSAL_PHRASE = "i can't help with that"


@dataclass(frozen=True)
class AskConfig:
    system_prompt: str
    max_history_messages: int = 6


def load_ask_prompt(policy_path: Path) -> str:
    """The ask_v1 prompt with the full policy text placed inside <policy> tags."""
    template = (PROMPTS_DIR / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    return template.replace("{policy}", policy_path.read_text(encoding="utf-8").strip())


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate input tokens before the call: characters / CHARS_PER_TOKEN, +4 per message.

    OpenRouter has no count-tokens endpoint, so this is an estimate. The real count
    comes back in the usage fields and both are logged, so the estimate can be checked.
    Rounded up, so the estimate errs high (the safe side for a budget check).
    """
    total = 0
    for message in messages:
        content = message["content"]
        if isinstance(content, list):  # content parts (used for prompt caching)
            content = "".join(part.get("text", "") for part in content)
        total += math.ceil(len(content) / CHARS_PER_TOKEN) + 4
    return total


def trim_history(history: list[ChatTurn], max_messages: int) -> list[ChatTurn]:
    """Keep only the most recent turns, and make the kept part start with a user turn."""
    kept = history[-max_messages:] if max_messages > 0 else []
    while kept and kept[0].role != "user":
        kept = kept[1:]
    return kept


def build_messages(
    question: str, history: list[ChatTurn], config: AskConfig
) -> tuple[list[dict[str, Any]], int]:
    """Messages for Claude, plus the estimated input tokens.

    The policy prompt is marked with cache_control so the provider can cache it
    between calls (it only works if the prompt is above the provider's minimum size).
    """
    system: dict[str, Any] = {
        "role": "system",
        "content": [
            {"type": "text", "text": config.system_prompt, "cache_control": {"type": "ephemeral"}}
        ],
    }
    turns = trim_history(history, config.max_history_messages)
    while True:
        messages: list[dict[str, Any]] = [
            system,
            *({"role": t.role, "content": t.content} for t in turns),
            {"role": "user", "content": question},
        ]
        estimate = estimate_tokens(messages)
        if estimate <= MAX_INPUT_TOKENS or not turns:
            return messages, estimate
        # Over budget: drop the oldest turn (and any assistant turn left at the front).
        turns = trim_history(turns[1:], len(turns))


def to_response(answer: str) -> AskResponse:
    """Find the sections the answer names, and whether the policy covered the question."""
    text = answer.strip()
    lowered = text.lower()
    covered = NOT_COVERED_PHRASE not in lowered and REFUSAL_PHRASE not in lowered
    sections = sorted(set(re.findall(r"Section (\d+)", text)), key=int) if covered else []
    return AskResponse(
        answer=text,
        sections=[f"Section {n}" for n in sections],
        covered=covered,
        prompt_version=PROMPT_VERSION,
    )


class AskError(Exception):
    """Claude's reply could not be used (empty or cut off)."""


async def ask(
    llm: ChatModel, question: str, history: list[ChatTurn], config: AskConfig
) -> AskResponse:
    messages, estimate = build_messages(question, history, config)
    reply = await llm.chat(
        messages,
        prompt_version=PROMPT_VERSION,
        purpose="ask",
        max_tokens=MAX_TOKENS,
        estimated_input_tokens=estimate,
    )
    if reply.finish_reason == "length":
        raise AskError("Claude's answer was cut off (max_tokens reached).")
    if not reply.content or not reply.content.strip():
        raise AskError("Claude returned an empty answer.")
    return to_response(reply.content)


def ask_stream(
    llm: ChatModel, question: str, history: list[ChatTurn], config: AskConfig
) -> AsyncIterator[str]:
    """Stream the answer text as it is generated."""
    messages, estimate = build_messages(question, history, config)
    return llm.stream_chat(
        messages,
        prompt_version=PROMPT_VERSION,
        purpose="ask_stream",
        max_tokens=MAX_TOKENS,
        estimated_input_tokens=estimate,
    )
