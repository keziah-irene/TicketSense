"""Tests for DirectoryClient retry rules, using a fake server (httpx.MockTransport).

No real directory service runs; each test decides what the "server" returns.
"""

import asyncio

import httpx

from app.directory_client import DirectoryClient, DirectoryResult

GITA = {
    "employee_id": "E1007",
    "name": "Gita (sample)",
    "department": "Engineering",
    "location": "Floor 4",
}


class FakeServer:
    """Plays back a list of responses (or exceptions) and counts the calls."""

    def __init__(self, *replies: httpx.Response | Exception) -> None:
        self.replies = list(replies)
        self.calls = 0
        self.last_request: httpx.Request | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.last_request = request
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        if isinstance(reply, Exception):
            raise reply
        return reply


def lookup(server: FakeServer, simulate: str | None = None) -> DirectoryResult:
    client = DirectoryClient(
        "http://directory.test",
        timeout_seconds=1.0,
        max_attempts=3,
        backoff_seconds=0,  # no real waiting in tests
        transport=httpx.MockTransport(server),
    )
    return asyncio.run(client.get_employee("E1007", simulate))


def test_ok_returns_employee() -> None:
    server = FakeServer(httpx.Response(200, json=GITA))
    result = lookup(server)
    assert result.status == "ok"
    assert result.employee is not None
    assert result.employee.name == "Gita (sample)"
    assert server.calls == 1


def test_404_returns_not_found_without_retry() -> None:
    server = FakeServer(httpx.Response(404, json={"detail": "not found"}))
    result = lookup(server)
    assert result == DirectoryResult(status="not_found")
    assert server.calls == 1


def test_503_is_retried_three_times_then_unavailable() -> None:
    server = FakeServer(httpx.Response(503))
    result = lookup(server)
    assert result == DirectoryResult(status="unavailable")
    assert server.calls == 3


def test_503_then_success_recovers_on_retry() -> None:
    server = FakeServer(httpx.Response(503), httpx.Response(200, json=GITA))
    assert lookup(server).status == "ok"
    assert server.calls == 2


def test_timeout_is_retried_three_times_then_unavailable() -> None:
    server = FakeServer(httpx.ReadTimeout("too slow"))
    result = lookup(server)
    assert result == DirectoryResult(status="unavailable")
    assert server.calls == 3


def test_timeout_then_success_recovers_on_retry() -> None:
    server = FakeServer(httpx.ReadTimeout("too slow"), httpx.Response(200, json=GITA))
    assert lookup(server).status == "ok"
    assert server.calls == 2


def test_other_4xx_is_not_retried() -> None:
    server = FakeServer(httpx.Response(400))
    assert lookup(server).status == "unavailable"
    assert server.calls == 1


def test_simulate_option_is_sent_as_query_parameter() -> None:
    server = FakeServer(httpx.Response(503))
    lookup(server, simulate="error")
    assert server.last_request is not None
    assert server.last_request.url.params["simulate"] == "error"


def test_regression_invalid_200_body_returns_unavailable() -> None:
    """Regression (review log #9): a 200 with an HTML body used to crash with JSONDecodeError."""
    server = FakeServer(httpx.Response(200, text="<html>proxy page</html>"))
    assert lookup(server) == DirectoryResult(status="unavailable")
    assert server.calls == 1
