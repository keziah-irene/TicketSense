"""SLA due time: created time + resolution hours for the priority (clock hours)."""

from datetime import datetime, timedelta
from pathlib import Path

from app.data_loader import OUTPUT_DATE_FORMAT, DataFileError, load_json


def load_sla_hours(path: Path) -> dict[str, int]:
    """Read sla_rules.json into {"P1": 4, "P2": 24, ...}."""
    error = DataFileError(
        f"{path.name} must have 'priorities' with 'resolution_hours' for each priority"
    )
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("priorities"), dict):
        raise error
    hours: dict[str, int] = {}
    for name, rule in data["priorities"].items():
        if not isinstance(rule, dict) or not isinstance(rule.get("resolution_hours"), int):
            raise error
        hours[name] = rule["resolution_hours"]
    return hours


def load_priority_meanings(path: Path) -> dict[str, str]:
    """Read sla_rules.json into {"P1": "Critical. Many people ...", ...} for the prompts."""
    data = load_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("priorities"), dict):
        raise DataFileError(f"{path.name} must have 'priorities'")
    meanings: dict[str, str] = {}
    for name, rule in data["priorities"].items():
        if not isinstance(rule, dict) or not isinstance(rule.get("meaning"), str):
            raise DataFileError(f"{path.name}: priority {name} needs a 'meaning'")
        meanings[name] = rule["meaning"]
    return meanings


def calculate_sla_due(created_at: str, priority: str, sla_hours: dict[str, int]) -> str:
    """Return created_at + the priority's hours, as YYYY-MM-DD HH:MM.

    Clock hours: nights and weekends count, so timedelta(hours=...) is enough.
    """
    if priority not in sla_hours:
        raise ValueError(f"Unknown priority {priority!r}; expected one of {sorted(sla_hours)}")
    created = datetime.strptime(created_at, OUTPUT_DATE_FORMAT)
    due = created + timedelta(hours=sla_hours[priority])
    return due.strftime(OUTPUT_DATE_FORMAT)
