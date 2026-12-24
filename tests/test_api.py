"""Status-code tests for the main app and the directory service."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import directory_service.main as directory
from app.models import TicketStatus
from app.ticket_store import TicketStore

VALID_TICKET = {
    "employee_id": "E1001",
    "channel": "portal",
    "subject": "Mouse",
    "description": "My mouse is broken.",
}


# ---------- Main app ----------


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_tickets_returns_all_clean_tickets(client: TestClient) -> None:
    response = client.get("/tickets")
    assert response.status_code == 200
    assert len(response.json()) == 20


def test_list_tickets_filters_by_status(client: TestClient) -> None:
    response = client.get("/tickets", params={"status": "in_progress"})
    assert response.status_code == 200
    assert {t["ticket_id"] for t in response.json()} == {"T1004", "T1013"}


def test_list_tickets_with_unknown_status_returns_422(client: TestClient) -> None:
    assert client.get("/tickets", params={"status": "banana"}).status_code == 422


def test_get_ticket_returns_200(client: TestClient) -> None:
    response = client.get("/tickets/T1007")
    assert response.status_code == 200
    assert response.json()["created_at"] == "2026-11-03 17:52"


def test_get_missing_ticket_returns_404(client: TestClient) -> None:
    response = client.get("/tickets/T9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket T9999 not found"


def test_create_ticket_returns_201(client: TestClient) -> None:
    response = client.post("/tickets", json=VALID_TICKET)
    assert response.status_code == 201
    body = response.json()
    assert body["ticket_id"] == "T1025"  # next after the highest id, T1024
    assert body["status"] == "open"
    assert client.get("/tickets/T1025").status_code == 200


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"description": "   "}, "only spaces"),
        ({"channel": "fax"}, "unknown channel"),
        ({"employee_id": "1001"}, "bad employee id"),
        ({"subject": ""}, "empty subject"),
        ({"status": "closed"}, "client may not set status"),
    ],
)
def test_create_ticket_with_invalid_input_returns_422(
    client: TestClient, change: dict[str, Any], why: str
) -> None:
    response = client.post("/tickets", json={**VALID_TICKET, **change})
    assert response.status_code == 422, why


def test_regression_invalid_row_is_skipped_not_fatal(data_dir: Path) -> None:
    """Regression (review log #8): one bad channel used to stop the app starting."""
    with open(data_dir / "tickets.csv", "a", encoding="utf-8") as f:
        f.write('T1031,2026-11-10 09:00,E1001,phone,Phone,"Raised by phone.",open\n')
    store = TicketStore.from_csv(data_dir / "tickets.csv")
    assert store.get("T1031") is None
    assert len(store.list_tickets()) == 20
    assert len(store.list_tickets(TicketStatus.CLOSED)) == 1


# ---------- Directory service ----------


@pytest.fixture
def directory_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Directory service test client; `slow` waits 0.01 s instead of 5 s."""
    monkeypatch.setattr(directory, "SLOW_SECONDS", 0.01)
    with TestClient(directory.app) as test_client:
        yield test_client


def test_directory_returns_employee(directory_client: TestClient) -> None:
    response = directory_client.get("/employees/E1007")
    assert response.status_code == 200
    assert response.json()["name"] == "Gita (sample)"


def test_directory_unknown_employee_returns_404(directory_client: TestClient) -> None:
    assert directory_client.get("/employees/E1099").status_code == 404


def test_directory_simulate_error_returns_503(directory_client: TestClient) -> None:
    response = directory_client.get("/employees/E1007", params={"simulate": "error"})
    assert response.status_code == 503


def test_directory_simulate_slow_still_returns_200(directory_client: TestClient) -> None:
    response = directory_client.get("/employees/E1007", params={"simulate": "slow"})
    assert response.status_code == 200


def test_directory_unknown_simulate_value_returns_422(directory_client: TestClient) -> None:
    response = directory_client.get("/employees/E1007", params={"simulate": "bogus"})
    assert response.status_code == 422
