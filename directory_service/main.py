"""Directory service: a separate small API that returns employee records.

Run:  uvicorn directory_service.main:app --port 8001 --reload

The `simulate` query option lets you test the main app's timeout and retry code:
    ?simulate=slow   waits SLOW_SECONDS before answering (longer than the client timeout)
    ?simulate=error  returns 503 Service Unavailable
"""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from enum import StrEnum
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

DEFAULT_EMPLOYEES_FILE = Path(__file__).resolve().parent.parent / "data" / "employees.json"
SLOW_SECONDS = 5.0


class Simulate(StrEnum):
    SLOW = "slow"
    ERROR = "error"


class Employee(BaseModel):
    employee_id: str
    name: str
    department: str
    location: str


def load_employees(path: Path) -> dict[str, Employee]:
    """Read employees.json into a dict keyed by employee_id."""
    try:
        with open(path, encoding="utf-8") as f:
            records = json.load(f)
    except FileNotFoundError:
        raise RuntimeError(f"Employees file not found: {path}") from None
    except json.JSONDecodeError as err:
        raise RuntimeError(
            f"{path.name} is not valid JSON: {err.msg} (line {err.lineno})"
        ) from None
    employees = [Employee.model_validate(record) for record in records]
    return {e.employee_id: e for e in employees}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    path = Path(os.getenv("EMPLOYEES_FILE", str(DEFAULT_EMPLOYEES_FILE)))
    app.state.employees = load_employees(path)
    yield


app = FastAPI(
    title="Directory service",
    description="Returns sample employee records. Synthetic data only.",
    version="0.2.0",
    lifespan=lifespan,
)


@app.get(
    "/employees/{employee_id}",
    response_model=Employee,
    responses={
        404: {"description": "Employee not found"},
        503: {"description": "Simulated outage (simulate=error)"},
    },
)
async def get_employee(
    employee_id: str, request: Request, simulate: Simulate | None = None
) -> Employee:
    """Return one employee. Use `simulate` to test slow or failing responses."""
    if simulate == Simulate.ERROR:
        raise HTTPException(status_code=503, detail="Directory temporarily unavailable")
    if simulate == Simulate.SLOW:
        await asyncio.sleep(SLOW_SECONDS)

    employees: dict[str, Employee] = request.app.state.employees
    employee = employees.get(employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")
    return employee
