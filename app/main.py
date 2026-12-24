"""TicketSense main API."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, status

from app.config import load_settings
from app.directory_client import DirectoryClient
from app.llm_client import ChatModel, LLMError, OpenRouterClient, UsageLogger
from app.models import HealthResponse, Ticket, TicketCreate, TicketStatus, TriageResponse
from app.sla import load_priority_meanings, load_sla_hours
from app.ticket_store import TicketStore
from app.triage import TriageConfig, TriageError, triage_ticket

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load settings, tickets, SLA rules and clients once, when the app starts."""
    settings = load_settings()
    sla_file = settings.data_dir / "sla_rules.json"
    app.state.settings = settings
    app.state.store = TicketStore.from_csv(settings.data_dir / "tickets.csv")
    app.state.triage_config = TriageConfig(
        sla_hours=load_sla_hours(sla_file),
        priority_meanings=load_priority_meanings(sla_file),
        prompt_version=settings.triage_prompt_version,
    )
    app.state.llm = OpenRouterClient(settings, UsageLogger(settings.output_dir / "usage_log.jsonl"))
    app.state.directory = DirectoryClient(
        settings.directory_base_url,
        timeout_seconds=settings.directory_timeout_seconds,
        max_attempts=settings.directory_max_attempts,
    )
    yield


app = FastAPI(
    title="TicketSense",
    description="AI help desk assistant: tickets, triage and policy answers.",
    version="0.4.0",
    lifespan=lifespan,
)


# ---------- Dependencies (tests override these with fakes) ----------


def get_store(request: Request) -> TicketStore:
    store: TicketStore = request.app.state.store
    return store


def get_llm(request: Request) -> ChatModel:
    llm: ChatModel = request.app.state.llm
    return llm


def get_directory(request: Request) -> DirectoryClient:
    directory: DirectoryClient = request.app.state.directory
    return directory


def get_triage_config(request: Request) -> TriageConfig:
    config: TriageConfig = request.app.state.triage_config
    return config


StoreDep = Annotated[TicketStore, Depends(get_store)]
LLMDep = Annotated[ChatModel, Depends(get_llm)]
DirectoryDep = Annotated[DirectoryClient, Depends(get_directory)]
TriageConfigDep = Annotated[TriageConfig, Depends(get_triage_config)]


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Confirms the app is running."""
    return HealthResponse()


@app.get("/tickets", response_model=list[Ticket], tags=["tickets"])
def list_tickets(store: StoreDep, status: TicketStatus | None = None) -> list[Ticket]:
    """List tickets. An unknown status value returns 422."""
    return store.list_tickets(status)


@app.get(
    "/tickets/{ticket_id}",
    response_model=Ticket,
    responses={404: {"description": "Ticket not found"}},
    tags=["tickets"],
)
def get_ticket(ticket_id: str, store: StoreDep) -> Ticket:
    """Show one ticket."""
    ticket = store.get(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
    return ticket


@app.post(
    "/tickets",
    response_model=Ticket,
    status_code=status.HTTP_201_CREATED,
    tags=["tickets"],
)
def create_ticket(data: TicketCreate, store: StoreDep) -> Ticket:
    """Create a ticket. Invalid input returns 422."""
    return store.create(data)


@app.post(
    "/tickets/{ticket_id}/triage",
    response_model=TriageResponse,
    responses={
        404: {"description": "Ticket not found"},
        502: {"description": "Claude's reply was refused, empty, truncated or invalid"},
    },
    tags=["triage"],
)
async def triage(
    ticket_id: str,
    store: StoreDep,
    llm: LLMDep,
    directory: DirectoryDep,
    config: TriageConfigDep,
    prompt_version: Literal["triage_v1", "triage_v2"] | None = None,
) -> TriageResponse:
    """Triage one ticket with Claude. The code adds sla_due, employee and directory_status."""
    ticket = store.get(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
    if prompt_version is not None:
        config = TriageConfig(
            sla_hours=config.sla_hours,
            priority_meanings=config.priority_meanings,
            prompt_version=prompt_version,
            temperature=config.temperature,
        )
    try:
        return await triage_ticket(ticket, llm, directory, config)
    except TriageError as err:
        logger.warning("Triage failed for %s: %s", ticket_id, err.kind)
        raise HTTPException(
            status_code=502, detail={"error": err.kind, "message": err.message}
        ) from None
    except LLMError as err:
        logger.warning("Triage failed for %s: LLM unavailable", ticket_id)
        raise HTTPException(
            status_code=502, detail={"error": "llm_unavailable", "message": str(err)}
        ) from None
