"""Client for the directory service, with a timeout and limited retries.

Retry rules (from the brief):
    - timeout          -> retry
    - 5xx server error -> retry
    - 404 not found    -> do NOT retry, return not_found
    - anything else    -> do NOT retry, return unavailable
After the last attempt fails, the result is "unavailable" so triage can carry on.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal

import httpx

from app.models import Employee

logger = logging.getLogger(__name__)

DirectoryStatus = Literal["ok", "not_found", "unavailable"]


@dataclass(frozen=True)
class DirectoryResult:
    status: DirectoryStatus
    employee: Employee | None = None


class DirectoryClient:
    """Looks up employees in the directory service."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 2.0,
        max_attempts: int = 3,
        backoff_seconds: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self.backoff_seconds = backoff_seconds
        # transport lets tests swap in a fake server (httpx.MockTransport).
        self._transport = transport

    async def get_employee(self, employee_id: str, simulate: str | None = None) -> DirectoryResult:
        url = f"{self.base_url}/employees/{employee_id}"
        params = {"simulate": simulate} if simulate else None

        async with httpx.AsyncClient(
            timeout=self.timeout_seconds, transport=self._transport
        ) as client:
            for attempt in range(1, self.max_attempts + 1):
                try:
                    response = await client.get(url, params=params)
                except httpx.TimeoutException:
                    logger.warning("Directory timeout (attempt %d/%d)", attempt, self.max_attempts)
                    await self._wait_before_retry(attempt)
                    continue
                except httpx.TransportError as err:
                    # Service not reachable (e.g. stopped). Not in the retry list: give up now.
                    logger.warning("Directory unreachable: %s", type(err).__name__)
                    return DirectoryResult(status="unavailable")

                if response.status_code == 200:
                    # A 200 with a broken body (not JSON, or wrong fields) must not crash triage.
                    # ValueError covers both json.JSONDecodeError and pydantic ValidationError.
                    try:
                        employee = Employee.model_validate(response.json())
                    except ValueError:
                        logger.warning("Directory returned 200 with an invalid body")
                        return DirectoryResult(status="unavailable")
                    return DirectoryResult(status="ok", employee=employee)
                if response.status_code == 404:
                    return DirectoryResult(status="not_found")
                if response.status_code >= 500:
                    logger.warning(
                        "Directory returned %d (attempt %d/%d)",
                        response.status_code,
                        attempt,
                        self.max_attempts,
                    )
                    await self._wait_before_retry(attempt)
                    continue
                # Other 4xx: retrying will not help.
                logger.warning("Directory returned %d, not retrying", response.status_code)
                return DirectoryResult(status="unavailable")

        return DirectoryResult(status="unavailable")

    async def _wait_before_retry(self, attempt: int) -> None:
        """Wait a little longer after each failed attempt (none after the last)."""
        if attempt < self.max_attempts:
            await asyncio.sleep(self.backoff_seconds * attempt)
