"""Tests for the SLA due-time calculation."""

import json
from pathlib import Path

import pytest

from app.data_loader import DataFileError
from app.sla import calculate_sla_due, load_sla_hours


def test_sla_hours_are_read_from_file(sla_hours: dict[str, int]) -> None:
    assert sla_hours == {"P1": 4, "P2": 24, "P3": 72, "P4": 120}


@pytest.mark.parametrize(
    ("priority", "expected_due"),
    [
        ("P1", "2026-11-03 21:52"),
        ("P2", "2026-11-04 17:52"),  # matches the brief's T1007 example
        ("P3", "2026-11-06 17:52"),
        ("P4", "2026-11-08 17:52"),  # runs over a weekend: clock hours, not working hours
    ],
)
def test_sla_due_for_each_priority(
    priority: str, expected_due: str, sla_hours: dict[str, int]
) -> None:
    assert calculate_sla_due("2026-11-03 17:52", priority, sla_hours) == expected_due


def test_sla_due_crosses_year_end(sla_hours: dict[str, int]) -> None:
    assert calculate_sla_due("2026-12-31 22:00", "P1", sla_hours) == "2027-01-01 02:00"


def test_sla_uses_hours_from_rules_not_hard_coded() -> None:
    assert calculate_sla_due("2026-11-03 10:00", "P1", {"P1": 1}) == "2026-11-03 11:00"


def test_unknown_priority_raises(sla_hours: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="Unknown priority 'P9'"):
        calculate_sla_due("2026-11-03 17:52", "P9", sla_hours)


def test_sla_rules_with_wrong_shape_gives_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "sla_rules.json"
    path.write_text(json.dumps({"P1": 4}), encoding="utf-8")
    with pytest.raises(DataFileError, match="must have 'priorities'"):
        load_sla_hours(path)
