"""LLM client: calls Claude through OpenRouter and logs usage for every call.

OpenRouter speaks the OpenAI Chat Completions format, so the `openai` SDK is used
with OpenRouter's base URL. Only this module talks to the network; the rest of the
app depends on the small `ChatModel` interface, so tests can pass in a fake.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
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


CUT_OFF_NOTICE = "\n\n[Answer cut off: the length limit was reached.]"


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
    cached_tokens: int = 0  # input tokens read from the prompt cache
    cache_write_tokens: int = 0  # input tokens written to the prompt cache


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
        estimated_input_tokens: int | None = None,
    ) -> LLMReply: ...

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        prompt_version: str,
        purpose: str,
        temperature: float = 0.0,
        max_tokens: int = 512,
        estimated_input_tokens: int | None = None,
    ) -> AsyncIterator[str]: ...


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

    def records(self) -> list[dict[str, Any]]:
        """All logged calls; a missing file means no calls yet. Bad lines are skipped."""
        if not self.path.exists():
            return []
        rows = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    logger.warning("Skipping unreadable line in %s", self.path.name)
        return rows

    def totals(self) -> dict[str, Any]:
        """Totals for GET /usage, overall and per prompt version."""
        rows = self.records()

        def summarise(group: list[dict[str, Any]]) -> dict[str, Any]:
            return {
                "calls": len(group),
                "input_tokens": sum(r.get("input_tokens", 0) for r in group),
                "output_tokens": sum(r.get("output_tokens", 0) for r in group),
                "cached_tokens": sum(r.get("cached_tokens", 0) for r in group),
                "estimated_cost_usd": round(sum(r.get("estimated_cost_usd", 0) for r in group), 6),
            }

        by_version: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            by_version.setdefault(row.get("prompt_version", "unknown"), []).append(row)
        durations = [r.get("duration_ms", 0) for r in rows]
        return {
            **summarise(rows),
            "average_duration_ms": round(sum(durations) / len(durations)) if durations else 0,
            "by_prompt_version": {v: summarise(g) for v, g in sorted(by_version.items())},
        }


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
        estimated_input_tokens: int | None = None,
    ) -> LLMReply:
        request = self._base_request(messages, temperature, max_tokens)
        if tools:
            request["tools"] = tools
        if tool_choice:
            request["tool_choice"] = tool_choice

        start = time.perf_counter()
        response, attempts = await self._create_with_retries(request)
        reply = _to_reply(response)
        self._log_usage(
            reply,
            prompt_version,
            purpose,
            attempts,
            time.perf_counter() - start,
            estimated_input_tokens,
        )
        return reply

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        prompt_version: str,
        purpose: str,
        temperature: float = 0.0,
        max_tokens: int = 512,
        estimated_input_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield the answer text piece by piece. Usage is logged when the stream ends.

        Retries apply only to opening the stream; once text has been sent to the
        client, a retry would repeat it, so a later failure is not retried.
        """
        request = self._base_request(messages, temperature, max_tokens)
        request["stream"] = True
        # Ask for a final chunk with the token counts (OpenAI-style stream option).
        request["stream_options"] = {"include_usage": True}

        start = time.perf_counter()
        stream, attempts = await self._create_with_retries(request)
        parts: list[str] = []
        usage: Any = None
        finish_reason: str | None = None
        try:
            async for chunk in stream:
                if getattr(chunk, "usage", None):
                    usage = chunk.usage
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                finish_reason = choice.finish_reason or finish_reason
                text = getattr(choice.delta, "content", None)
                if text:
                    parts.append(text)
                    yield text
            # The 200 status was sent with the first piece, so a cut-off answer cannot
            # become a 502 here. Say so at the end of the text instead.
            if finish_reason == "length":
                yield CUT_OFF_NOTICE
        finally:
            # Logged even if the client disconnects part-way through.
            input_tokens, output_tokens, cached, cache_write = _usage_numbers(usage)
            reply = LLMReply(
                content="".join(parts),
                finish_reason=finish_reason,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached,
                cache_write_tokens=cache_write,
            )
            self._log_usage(
                reply,
                prompt_version,
                purpose,
                attempts,
                time.perf_counter() - start,
                estimated_input_tokens,
            )

    def _base_request(
        self, messages: list[dict[str, Any]], temperature: float, max_tokens: int
    ) -> dict[str, Any]:
        if not self.settings.openrouter_api_key or not self.settings.llm_model:
            raise LLMError("OPENROUTER_API_KEY and LLM_MODEL must be set in .env")
        return {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

    async def _create_with_retries(self, request: dict[str, Any]) -> tuple[Any, int]:
        """Send the request; retry rate limits, timeouts and 5xx with increasing waits."""
        attempts = self.settings.llm_max_attempts
        for attempt in range(1, attempts + 1):
            try:
                response = await self._client.chat.completions.create(**request)
                return response, attempt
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
        raise LLMError("LLM_MAX_ATTEMPTS must be at least 1")

    def _log_usage(
        self,
        reply: LLMReply,
        prompt_version: str,
        purpose: str,
        attempts: int,
        seconds: float,
        estimated_input_tokens: int | None,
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
                "estimated_input_tokens": estimated_input_tokens,
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "cached_tokens": reply.cached_tokens,
                "cache_write_tokens": reply.cache_write_tokens,
                "estimated_cost_usd": round(cost, 8),
                "duration_ms": round(seconds * 1000),
                "attempts": attempts,
                "finish_reason": reply.finish_reason,
            }
        )


def _usage_numbers(usage: Any) -> tuple[int, int, int, int]:
    """(input, output, cache read, cache write) tokens; missing values count as 0."""
    details = getattr(usage, "prompt_tokens_details", None)
    return (
        getattr(usage, "prompt_tokens", 0) or 0,
        getattr(usage, "completion_tokens", 0) or 0,
        getattr(details, "cached_tokens", 0) or 0,
        getattr(details, "cache_write_tokens", 0) or 0,
    )


def _to_reply(response: Any) -> LLMReply:
    """Convert the SDK response into an LLMReply. Missing parts become empty values."""
    input_tokens, output_tokens, cached, cache_write = _usage_numbers(
        getattr(response, "usage", None)
    )
    tokens = LLMReply(
        content=None,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached,
        cache_write_tokens=cache_write,
    )
    if not response.choices:
        return tokens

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
        input_tokens=tokens.input_tokens,
        output_tokens=tokens.output_tokens,
        cached_tokens=tokens.cached_tokens,
        cache_write_tokens=tokens.cache_write_tokens,
    )
