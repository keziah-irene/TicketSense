"""Pydantic models for tickets, employees and API responses."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class TicketStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Channel(str, Enum):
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
