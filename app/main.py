"""TicketSense main API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status

from app.config import load_settings
from app.models import HealthResponse, Ticket, TicketCreate, TicketStatus
from app.ticket_store import TicketStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load settings and tickets once, when the app starts."""
    settings = load_settings()
    app.state.settings = settings
    app.state.store = TicketStore.from_csv(settings.data_dir / "tickets.csv")
    yield


app = FastAPI(
    title="TicketSense",
    description="AI help desk assistant: tickets, triage and policy answers.",
    version="0.2.0",
    lifespan=lifespan,
)


def get_store(request: Request) -> TicketStore:
    """Dependency: the shared ticket store (tests can override this)."""
    store: TicketStore = request.app.state.store
    return store


StoreDep = Annotated[TicketStore, Depends(get_store)]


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
