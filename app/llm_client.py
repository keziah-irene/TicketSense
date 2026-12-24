"""LLM client: calls Claude through OpenRouter and logs usage for every call.

OpenRouter speaks the OpenAI Chat Completions format, so the `openai` SDK is used
with OpenRouter's base URL. Only this module talks to the network; the rest of the
app depends on the small `ChatModel` interface, so tests can pass in a fake.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import openai
from openai import AsyncOpenAI

from app.config import Settings

logger = logging.getLogger(__name__)

# Errors worth retrying: rate limits (429), timeouts, connection drops and 5xx.
RETRYABLE_ERRORS = (
    openai.RateLimitError,
    openai.APITimeoutError,
    openai.APIConnectionError,
    openai.InternalServerError,
)


class LLMError(Exception):
    """The LLM could not be reached or is not configured."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text, exactly as the model sent it (may be invalid)


@dataclass(frozen=True)
class LLMReply:
    """The parts of a reply the app needs, independent of the SDK's classes."""

    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    refusal: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0


class ChatModel(Protocol):
    """What the app needs from an LLM. OpenRouterClient and the test fake both match it."""

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        prompt_version: str,
        purpose: str,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: dict[str, Any] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> LLMReply: ...


def estimate_cost(
    input_tokens: int, output_tokens: int, price_in_per_mtok: float, price_out_per_mtok: float
) -> float:
    """Estimated cost in USD, using the per-million-token prices from settings."""
    return (input_tokens * price_in_per_mtok + output_tokens * price_out_per_mtok) / 1_000_000


class UsageLogger:
    """Appends one JSON line per LLM call. Never logs prompts, ticket text or keys."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def log(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")


class OpenRouterClient:
    """ChatModel that calls Claude through OpenRouter, with retries and usage logging."""

    def __init__(
        self,
        settings: Settings,
        usage_logger: UsageLogger,
        backoff_seconds: float = 1.0,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self.settings = settings
        self.usage_logger = usage_logger
        self.backoff_seconds = backoff_seconds
        # max_retries=0: the SDK must not retry on its own; this class owns the retry rules.
        self._client = client or AsyncOpenAI(
            api_key=settings.openrouter_api_key or "not-set",
            base_url=settings.openrouter_base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        prompt_version: str,
        purpose: str,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: dict[str, Any] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> LLMReply:
        if not self.settings.openrouter_api_key or not self.settings.llm_model:
            raise LLMError("OPENROUTER_API_KEY and LLM_MODEL must be set in .env")

        request: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            request["tools"] = tools
        if tool_choice:
            request["tool_choice"] = tool_choice

        start = time.perf_counter()
        attempts = self.settings.llm_max_attempts
        for attempt in range(1, attempts + 1):
            try:
                response = await self._client.chat.completions.create(**request)
                break
            except RETRYABLE_ERRORS as err:
                logger.warning(
                    "LLM call failed: %s (attempt %d/%d)", type(err).__name__, attempt, attempts
                )
                if attempt == attempts:
                    raise LLMError(f"LLM unavailable after {attempts} attempts") from err
                # Increasing waits: 1 s, 2 s, 4 s ... (backoff * 2^(attempt-1)).
                await asyncio.sleep(self.backoff_seconds * 2 ** (attempt - 1))
            except openai.APIStatusError as err:
                # Other 4xx (bad request, auth, no credit): retrying will not help.
                raise LLMError(f"LLM request rejected with status {err.status_code}") from err

        reply = _to_reply(response)
        self._log_usage(reply, prompt_version, purpose, attempt, time.perf_counter() - start)
        return reply

    def _log_usage(
        self, reply: LLMReply, prompt_version: str, purpose: str, attempts: int, seconds: float
    ) -> None:
        cost = estimate_cost(
            reply.input_tokens,
            reply.output_tokens,
            self.settings.price_input_per_mtok,
            self.settings.price_output_per_mtok,
        )
        self.usage_logger.log(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "purpose": purpose,
                "prompt_version": prompt_version,
                "model": self.settings.llm_model,
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "cached_tokens": reply.cached_tokens,
                "estimated_cost_usd": round(cost, 8),
                "duration_ms": round(seconds * 1000),
                "attempts": attempts,
                "finish_reason": reply.finish_reason,
            }
        )


def _to_reply(response: Any) -> LLMReply:
    """Convert the SDK response into an LLMReply. Missing parts become empty values."""
    usage = getattr(response, "usage", None)
    details = getattr(usage, "prompt_tokens_details", None)
    input_tokens: int = getattr(usage, "prompt_tokens", 0) or 0
    output_tokens: int = getattr(usage, "completion_tokens", 0) or 0
    cached_tokens: int = getattr(details, "cached_tokens", 0) or 0
    if not response.choices:
        return LLMReply(
            content=None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
        )

    choice = response.choices[0]
    message = choice.message
    tool_calls = [
        ToolCall(id=call.id, name=call.function.name, arguments=call.function.arguments or "")
        for call in (message.tool_calls or [])
    ]
    return LLMReply(
        content=message.content,
        tool_calls=tool_calls,
        finish_reason=choice.finish_reason,
        refusal=getattr(message, "refusal", None),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
    )
