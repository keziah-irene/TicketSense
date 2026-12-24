"""In-memory ticket store: the one place that holds and changes tickets."""

import logging
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from app.data_loader import OUTPUT_DATE_FORMAT, clean_tickets, read_csv_rows
from app.models import Ticket, TicketCreate, TicketStatus

logger = logging.getLogger(__name__)


class TicketStore:
    """Holds tickets in memory. New tickets are lost when the app restarts."""

    def __init__(self, tickets: list[Ticket]) -> None:
        self._tickets: dict[str, Ticket] = {t.ticket_id: t for t in tickets}

    @classmethod
    def from_csv(cls, tickets_csv: Path) -> "TicketStore":
        """Load raw tickets.csv and run the Milestone 1 cleaning rules on it."""
        clean_rows, _rejected, _duplicates = clean_tickets(read_csv_rows(tickets_csv))
        tickets = []
        for row in clean_rows:
            # One bad row (e.g. an unknown channel) must not stop the whole app starting.
            try:
                tickets.append(Ticket.model_validate(row))
            except ValidationError as err:
                logger.warning(
                    "Skipping ticket %s: %d invalid field(s)",
                    row.get("ticket_id"),
                    err.error_count(),
                )
        return cls(tickets)

    def list_tickets(self, status: TicketStatus | None = None) -> list[Ticket]:
        tickets = list(self._tickets.values())
        if status is not None:
            tickets = [t for t in tickets if t.status == status]
        return tickets

    def get(self, ticket_id: str) -> Ticket | None:
        return self._tickets.get(ticket_id)

    def create(self, data: TicketCreate) -> Ticket:
        ticket = Ticket(
            ticket_id=self._next_id(),
            created_at=datetime.now().strftime(OUTPUT_DATE_FORMAT),
            employee_id=data.employee_id,
            channel=data.channel,
            subject=data.subject,
            description=data.description,
            status=TicketStatus.OPEN,
        )
        self._tickets[ticket.ticket_id] = ticket
        return ticket

    def _next_id(self) -> str:
        """Next id after the highest existing number, e.g. T1024 -> T1025."""
        numbers = [int(tid[1:]) for tid in self._tickets]
        return f"T{max(numbers, default=1000) + 1}"
