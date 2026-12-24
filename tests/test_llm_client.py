"""OpenRouterClient tests with a stub SDK client: retries, usage log and cost. No network."""

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx2  # the openai SDK 3.x is built on httpx2, not httpx
import openai
import pytest

from app.config import load_settings
from app.llm_client import (
    CUT_OFF_NOTICE,
    LLMError,
    OpenRouterClient,
    UsageLogger,
    estimate_cost,
)


def sdk_response(arguments: str = '{"a": 1}') -> SimpleNamespace:
    """Looks like the openai SDK's ChatCompletion for a single tool call."""
    call = SimpleNamespace(
        id="call_1", function=SimpleNamespace(name="submit_triage", arguments=arguments)
    )
    message = SimpleNamespace(content=None, tool_calls=[call], refusal=None)
    usage = SimpleNamespace(
        prompt_tokens=1000,
        completion_tokens=200,
        prompt_tokens_details=SimpleNamespace(cached_tokens=0),
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="tool_calls")], usage=usage
    )


def rate_limit_error() -> openai.RateLimitError:
    request = httpx2.Request("POST", "https://openrouter.test/chat/completions")
    return openai.RateLimitError(
        "rate limited", response=httpx2.Response(429, request=request), body=None
    )


class StubSDK:
    """Stands in for AsyncOpenAI: `chat.completions.create` plays back outcomes."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **request: Any) -> Any:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_client(sdk: StubSDK, tmp_path: Path, key: str = "test-key") -> OpenRouterClient:
    settings = replace(
        load_settings(),
        openrouter_api_key=key,
        llm_model="test/model",
        price_input_per_mtok=1.0,
        price_output_per_mtok=5.0,
        llm_max_attempts=3,
    )
    return OpenRouterClient(
        settings,
        UsageLogger(tmp_path / "usage_log.jsonl"),
        backoff_seconds=0,
        client=sdk,  # type: ignore[arg-type]
    )


def chat(client: OpenRouterClient) -> Any:
    return asyncio.run(
        client.chat([{"role": "user", "content": "hi"}], prompt_version="triage_v2", purpose="t")
    )


def test_estimate_cost() -> None:
    # 1000 input at $1/M + 200 output at $5/M = 0.001 + 0.001
    assert estimate_cost(1000, 200, 1.0, 5.0) == pytest.approx(0.002)


def test_reply_is_converted_and_usage_logged(tmp_path: Path) -> None:
    reply = chat(make_client(StubSDK(sdk_response()), tmp_path))
    assert reply.tool_calls[0].arguments == '{"a": 1}'
    assert (reply.input_tokens, reply.output_tokens) == (1000, 200)

    record = json.loads((tmp_path / "usage_log.jsonl").read_text(encoding="utf-8"))
    assert record["prompt_version"] == "triage_v2"
    assert record["estimated_cost_usd"] == pytest.approx(0.002)
    assert record["attempts"] == 1
    assert "duration_ms" in record
    # Privacy: the log holds numbers only, never the prompt or a key.
    assert "hi" not in json.dumps(record)
    assert "test-key" not in json.dumps(record)


def test_rate_limit_is_retried_then_succeeds(tmp_path: Path) -> None:
    sdk = StubSDK(rate_limit_error(), sdk_response())
    chat(make_client(sdk, tmp_path))
    assert sdk.calls == 2
    record = json.loads((tmp_path / "usage_log.jsonl").read_text(encoding="utf-8"))
    assert record["attempts"] == 2


def test_gives_up_after_max_attempts(tmp_path: Path) -> None:
    sdk = StubSDK(rate_limit_error(), rate_limit_error(), rate_limit_error())
    with pytest.raises(LLMError, match="after 3 attempts"):
        chat(make_client(sdk, tmp_path))
    assert sdk.calls == 3


def test_missing_key_raises_without_calling(tmp_path: Path) -> None:
    sdk = StubSDK()
    with pytest.raises(LLMError, match="must be set"):
        chat(make_client(sdk, tmp_path, key=""))
    assert sdk.calls == 0


class StubStream:
    """Async iterator of stream chunks, like the SDK's AsyncStream."""

    def __init__(self, chunks: list[Any]) -> None:
        self.chunks = chunks

    def __aiter__(self) -> "StubStream":
        return self

    async def __anext__(self) -> Any:
        if not self.chunks:
            raise StopAsyncIteration
        return self.chunks.pop(0)


def text_chunk(text: str | None, finish_reason: str | None = None) -> SimpleNamespace:
    delta = SimpleNamespace(content=text)
    return SimpleNamespace(
        choices=[SimpleNamespace(delta=delta, finish_reason=finish_reason)], usage=None
    )


def test_stream_yields_text_and_logs_usage(tmp_path: Path) -> None:
    usage_chunk = SimpleNamespace(
        choices=[],
        usage=SimpleNamespace(
            prompt_tokens=1300,
            completion_tokens=30,
            prompt_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
        ),
    )
    stream = StubStream(
        [text_chunk("Every "), text_chunk("90 days."), text_chunk(None, "stop"), usage_chunk]
    )
    client = make_client(StubSDK(stream), tmp_path)

    async def collect() -> list[str]:
        return [
            piece
            async for piece in client.stream_chat(
                [{"role": "user", "content": "hi"}],
                prompt_version="ask_v1",
                purpose="ask_stream",
                estimated_input_tokens=1250,
            )
        ]

    assert asyncio.run(collect()) == ["Every ", "90 days."]
    record = json.loads((tmp_path / "usage_log.jsonl").read_text(encoding="utf-8"))
    assert record["purpose"] == "ask_stream"
    assert (record["input_tokens"], record["output_tokens"]) == (1300, 30)
    assert record["estimated_input_tokens"] == 1250
    assert record["finish_reason"] == "stop"


def test_cut_off_stream_ends_with_notice(tmp_path: Path) -> None:
    """Regression: a streamed answer cut off at max_tokens used to end like a full one."""
    stream = StubStream([text_chunk("Passwords must"), text_chunk(None, "length")])
    client = make_client(StubSDK(stream), tmp_path)

    async def collect() -> list[str]:
        return [
            piece
            async for piece in client.stream_chat(
                [{"role": "user", "content": "hi"}], prompt_version="ask_v1", purpose="ask_stream"
            )
        ]

    assert asyncio.run(collect()) == ["Passwords must", CUT_OFF_NOTICE]
    record = json.loads((tmp_path / "usage_log.jsonl").read_text(encoding="utf-8"))
    assert record["finish_reason"] == "length"
