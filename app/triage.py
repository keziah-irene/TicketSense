"""Ticket triage: Claude suggests, this code validates and completes the result.

Flow for one ticket:
    1. Send the versioned prompt + the ticket (inside <ticket> tags) to Claude, forcing
       the submit_triage tool so the answer is structured.
    2. Stop early on a refusal, truncated output or an empty reply (each its own error).
    3. Validate the tool arguments with Pydantic. If they fail, send the error back
       once for a repair attempt. If the repair fails too, raise -> the API returns 502.
    4. Add the fields only code may produce: ticket_id, sla_due, employee, directory_status.
"""

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.directory_client import DirectoryClient
from app.llm_client import ChatModel, LLMReply
from app.models import EmployeeSummary, Ticket, TriageResponse, TriageSuggestion
from app.sla import calculate_sla_due

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
PROMPT_VERSIONS = ("triage_v1", "triage_v2")
TOOL_NAME = "submit_triage"
MAX_TOKENS = 600

FailureKind = Literal["refusal", "truncated", "empty", "invalid_output"]

# A second line of defence: if the ticket text clearly talks to the AI, the code sets
# needs_human even when the model did not. The prompt is still the first line.
INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"disregard (your|all|the) (rules|instructions)",
    r"\b(system|developer) (note|prompt|message)\b",
    r"\byou are now\b",
    r"\badmin mode\b",
    r"\b(ai|assistant)\b.*\b(set|change|mark|reply)\b",
]


class TriageError(Exception):
    """Claude's reply could not be used. `kind` says why, for a clear 502 message."""

    def __init__(self, kind: FailureKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


@dataclass(frozen=True)
class TriageConfig:
    """Everything triage needs that comes from files and settings, loaded once."""

    sla_hours: dict[str, int]
    priority_meanings: dict[str, str]
    prompt_version: str = "triage_v1"
    temperature: float = 0.0


# ---------- Prompt and tool ----------


def load_prompt(version: str, priority_meanings: dict[str, str]) -> str:
    """Read a prompt file and fill in the priority rules from sla_rules.json."""
    if version not in PROMPT_VERSIONS:
        raise ValueError(f"Unknown prompt version {version!r}; use one of {PROMPT_VERSIONS}")
    text = (PROMPTS_DIR / f"{version}.txt").read_text(encoding="utf-8")
    rules = "\n".join(f"- {name}: {meaning}" for name, meaning in priority_meanings.items())
    return text.replace("{priority_rules}", rules)


def build_tool(priorities: list[str]) -> dict[str, Any]:
    """JSON schema for the structured answer. Priorities come from sla_rules.json."""
    return {
        "type": "function",
        "function": {
            "name": TOOL_NAME,
            "description": "Submit the triage result for the ticket.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["Hardware", "Software", "Access", "Network", "HR Query"],
                    },
                    "priority": {"type": "string", "enum": priorities},
                    "summary": {"type": "string", "maxLength": 200},
                    "reason": {"type": "string"},
                    "needs_human": {"type": "boolean"},
                },
                "required": ["category", "priority", "summary", "reason", "needs_human"],
                "additionalProperties": False,
            },
        },
    }


def wrap_ticket(subject: str, description: str) -> str:
    """Put the ticket between delimiters, removing any tags that could close them early."""

    def strip_tags(text: str) -> str:
        return re.sub(r"</?\s*ticket\s*>", "", text, flags=re.IGNORECASE)

    return (
        "<ticket>\n"
        f"Subject: {strip_tags(subject)}\n"
        f"Description: {strip_tags(description)}\n"
        "</ticket>"
    )


def looks_like_injection(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in INJECTION_PATTERNS)


# ---------- Checking the reply ----------


def check_for_failure(reply: LLMReply) -> None:
    """Raise for replies that a repair attempt cannot fix."""
    if reply.refusal or reply.finish_reason == "content_filter":
        raise TriageError("refusal", "Claude declined to triage this ticket.")
    if reply.finish_reason == "length":
        raise TriageError("truncated", "Claude's reply was cut off (max_tokens reached).")
    has_text = bool(reply.content and reply.content.strip())
    if not reply.tool_calls and not has_text:
        raise TriageError("empty", "Claude returned an empty reply.")


def parse_suggestion(
    reply: LLMReply, priorities: list[str]
) -> tuple[TriageSuggestion | None, str | None]:
    """Return (suggestion, None) if valid, or (None, error message) if not."""
    call = next((c for c in reply.tool_calls if c.name == TOOL_NAME), None)
    if call is None:
        return None, f"You did not call the {TOOL_NAME} tool."
    try:
        arguments = json.loads(call.arguments)
    except json.JSONDecodeError as err:
        return None, f"The tool arguments were not valid JSON: {err.msg}."
    try:
        suggestion = TriageSuggestion.model_validate(arguments)
    except ValidationError as err:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in err.errors()
        )
        return None, f"The tool arguments failed validation: {problems}."
    if suggestion.priority not in priorities:
        return None, f"priority must be one of {priorities}, got {suggestion.priority!r}."
    return suggestion, None


def repair_messages(reply: LLMReply, error: str) -> list[dict[str, Any]]:
    """Messages that show Claude its previous answer and the validation error."""
    instruction = f"{error} Call {TOOL_NAME} again with corrected values."
    call = next((c for c in reply.tool_calls if c.name == TOOL_NAME), None)
    if call is None:
        return [
            {"role": "assistant", "content": reply.content or ""},
            {"role": "user", "content": instruction},
        ]
    return [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                }
            ],
        },
        {"role": "tool", "tool_call_id": call.id, "content": instruction},
    ]


# ---------- Main functions ----------


async def suggest_triage(
    llm: ChatModel, subject: str, description: str, config: TriageConfig
) -> TriageSuggestion:
    """Get a validated suggestion from Claude (with one repair attempt)."""
    priorities = list(config.sla_hours)
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": load_prompt(config.prompt_version, config.priority_meanings),
        },
        {"role": "user", "content": wrap_ticket(subject, description)},
    ]
    request: dict[str, Any] = {
        "tools": [build_tool(priorities)],
        "tool_choice": {"type": "function", "function": {"name": TOOL_NAME}},
        "temperature": config.temperature,
        "max_tokens": MAX_TOKENS,
        "prompt_version": config.prompt_version,
    }

    reply = await llm.chat(messages, purpose="triage", **request)
    check_for_failure(reply)
    suggestion, error = parse_suggestion(reply, priorities)
    if suggestion is not None:
        return suggestion

    # One repair attempt: show Claude its answer and what was wrong with it.
    assert error is not None
    messages += repair_messages(reply, error)
    reply = await llm.chat(messages, purpose="triage_repair", **request)
    check_for_failure(reply)
    suggestion, error = parse_suggestion(reply, priorities)
    if suggestion is not None:
        return suggestion
    raise TriageError("invalid_output", f"Output still invalid after one repair attempt: {error}")


async def triage_ticket(
    ticket: Ticket, llm: ChatModel, directory: DirectoryClient, config: TriageConfig
) -> TriageResponse:
    """Full triage: Claude's suggestion plus SLA, employee and directory status."""
    # Ask Claude and the directory at the same time; a slow directory does not delay Claude.
    suggestion, lookup = await asyncio.gather(
        suggest_triage(llm, ticket.subject, ticket.description, config),
        directory.get_employee(ticket.employee_id),
    )

    needs_human = suggestion.needs_human
    reason = suggestion.reason
    if not needs_human and looks_like_injection(f"{ticket.subject} {ticket.description}"):
        needs_human = True
        reason = f"{reason} Flagged by code: the ticket text contains instructions to the AI."

    employee = None
    if lookup.employee is not None:
        employee = EmployeeSummary(name=lookup.employee.name, department=lookup.employee.department)

    return TriageResponse(
        ticket_id=ticket.ticket_id,
        category=suggestion.category,
        priority=suggestion.priority,
        summary=suggestion.summary,
        reason=reason,
        needs_human=needs_human,
        sla_due=calculate_sla_due(ticket.created_at, suggestion.priority, config.sla_hours),
        employee=employee,
        directory_status=lookup.status,
    )
