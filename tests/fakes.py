"""Test doubles: a fake LLM and fake directory servers. No network, no API key, no cost."""

import json
from typing import Any

import httpx

from app.directory_client import DirectoryClient
from app.llm_client import LLMError, LLMReply, ToolCall

GITA = {
    "employee_id": "E1007",
    "name": "Gita (sample)",
    "department": "Engineering",
    "location": "Floor 4",
}

VALID_ARGS: dict[str, Any] = {
    "category": "Access",
    "priority": "P2",
    "summary": "Employee is locked out after three failed logins.",
    "reason": "One person cannot work.",
    "needs_human": False,
}


def tool_reply(arguments: dict[str, Any] | str, finish_reason: str = "tool_calls") -> LLMReply:
    """A reply in which the model called submit_triage with these arguments."""
    text = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return LLMReply(
        content=None,
        tool_calls=[ToolCall(id="call_1", name="submit_triage", arguments=text)],
        finish_reason=finish_reason,
        input_tokens=500,
        output_tokens=60,
    )


class FakeLLM:
    """Plays back prepared replies (or raises LLMError) and records every request."""

    def __init__(self, *replies: LLMReply | LLMError) -> None:
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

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
        self.calls.append(
            {
                "messages": [dict(m) for m in messages],
                "prompt_version": prompt_version,
                "purpose": purpose,
                "tools": tools,
                "tool_choice": tool_choice,
                "temperature": temperature,
            }
        )
        reply = self.replies.pop(0)
        if isinstance(reply, LLMError):
            raise reply
        return reply


def directory_up() -> DirectoryClient:
    """Directory that knows only E1007 (Gita); everyone else is 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/E1007"):
            return httpx.Response(200, json=GITA)
        return httpx.Response(404)

    return DirectoryClient(
        "http://directory.test", backoff_seconds=0, transport=httpx.MockTransport(handler)
    )


def directory_down() -> DirectoryClient:
    """Directory that cannot be reached, as when the service is stopped."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    return DirectoryClient(
        "http://directory.test", backoff_seconds=0, transport=httpx.MockTransport(handler)
    )
