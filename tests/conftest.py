"""Shared pytest fixtures. No test here needs an API key or network access."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.sla import load_sla_hours

PROJECT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A private copy of the starter data, so tests can break files safely."""
    copy = tmp_path / "data"
    shutil.copytree(PROJECT_DATA_DIR, copy)
    return copy


@pytest.fixture
def sla_hours() -> dict[str, int]:
    """Priority -> hours, read from the real sla_rules.json."""
    return load_sla_hours(PROJECT_DATA_DIR / "sla_rules.json")


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Main app test client. `with` runs start-up, so each test gets a fresh store."""
    with TestClient(app) as test_client:
        yield test_client
