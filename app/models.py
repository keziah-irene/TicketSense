"""Pydantic models for tickets, employees and API responses."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Channel(StrEnum):
    PORTAL = "portal"
    EMAIL = "email"
    CHAT = "chat"


class Ticket(BaseModel):
    """A cleaned ticket, as stored and returned by the API."""

    ticket_id: str = Field(pattern=r"^T\d{4,}$", examples=["T1007"])
    created_at: str = Field(
        pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", examples=["2026-11-03 17:52"]
    )
    employee_id: str = Field(examples=["E1007"])
    channel: Channel
    subject: str
    description: str
    status: TicketStatus


class TicketCreate(BaseModel):
    """Body for POST /tickets. The server sets ticket_id, created_at and status."""

    # Strip spaces first, so a description of only spaces fails min_length (422).
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    employee_id: str = Field(pattern=r"^E\d{4}$", examples=["E1007"])
    channel: Channel
    subject: str = Field(min_length=1, max_length=120, examples=["Locked out"])
    description: str = Field(
        min_length=1, max_length=2000, examples=["I am locked out after three failed logins."]
    )


class Employee(BaseModel):
    """An employee record from the directory service."""

    employee_id: str
    name: str
    department: str
    location: str


class HealthResponse(BaseModel):
    status: str = "ok"


# ---------- Triage ----------


class Category(StrEnum):
    HARDWARE = "Hardware"
    SOFTWARE = "Software"
    ACCESS = "Access"
    NETWORK = "Network"
    HR_QUERY = "HR Query"


class TriageSuggestion(BaseModel):
    """The part Claude produces. Validated before the code trusts any of it."""

    # extra="forbid": an invented field is a validation error, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    category: Category
    # Checked against the priorities in sla_rules.json by the triage code (not hard-coded).
    priority: str
    summary: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=500)
    # StrictBool: the string "false" is rejected, only a real true/false is accepted.
    needs_human: StrictBool


class EmployeeSummary(BaseModel):
    name: str
    department: str


class TriageResponse(BaseModel):
    """Full triage result: Claude's suggestion plus the fields the code calculates."""

    ticket_id: str
    category: Category
    priority: str
    summary: str
    reason: str
    needs_human: bool
    sla_due: str
    employee: EmployeeSummary | None
    directory_status: Literal["ok", "not_found", "unavailable"]


# ---------- /ask ----------


class ChatTurn(BaseModel):
    """One earlier message in the conversation."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(
        min_length=1, max_length=1000, examples=["How often do I have to change my password?"]
    )
    history: list[ChatTurn] = Field(default_factory=list, max_length=50)
    stream: bool = False


class AskResponse(BaseModel):
    answer: str
    sections: list[str] = Field(description="Policy sections named in the answer")
    covered: bool = Field(description="False when the policy does not cover the question")
    prompt_version: str


# ---------- /usage ----------


class UsageTotals(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    estimated_cost_usd: float


class UsageResponse(UsageTotals):
    average_duration_ms: int
    by_prompt_version: dict[str, UsageTotals]
