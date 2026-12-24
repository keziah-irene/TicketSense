"""Clean the raw ticket data (Milestone 1: plain Python version).

Reads data/tickets.csv, applies the cleaning rules in order, and writes:
    output/tickets_clean.csv     rows that passed every rule
    output/tickets_rejected.csv  rows that failed a rule, with a reason

Run from the project root:
    python -m app.data_loader
"""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"

REQUIRED_COLUMNS = [
    "ticket_id",
    "created_at",
    "employee_id",
    "channel",
    "subject",
    "description",
    "status",
]

# Accepted input date formats. Slash dates are DD/MM/YYYY (not US style).
INPUT_DATE_FORMATS = ["%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"]
OUTPUT_DATE_FORMAT = "%Y-%m-%d %H:%M"


class DataFileError(Exception):
    """A data file is missing, has missing columns, or cannot be parsed."""


# ---------- Reading files ----------


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read a CSV file into a list of dicts and check the required columns."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            columns = reader.fieldnames or []
            missing = [col for col in REQUIRED_COLUMNS if col not in columns]
            if missing:
                raise DataFileError(
                    f"{path.name} is missing required column(s): {', '.join(missing)}"
                )
            rows = []
            for row in reader:
                # csv puts extra values under the key None; that would crash trim_row.
                if None in row:
                    raise DataFileError(
                        f"{path.name} line {reader.line_num} has more fields than the header"
                    )
                rows.append(row)
            return rows
    except FileNotFoundError:
        raise DataFileError(f"Data file not found: {path}") from None


def load_json(path: Path) -> object:
    """Load a JSON file, with clear messages for a missing or broken file."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise DataFileError(f"Data file not found: {path}") from None
    except json.JSONDecodeError as err:
        raise DataFileError(
            f"{path.name} is not valid JSON (line {err.lineno}, column {err.colno}): {err.msg}"
        ) from None


# ---------- Cleaning rules ----------


def trim_row(row: dict[str, str]) -> dict[str, str]:
    """Rule 1: trim spaces from every text field and lowercase the channel."""
    trimmed = {}
    for key, value in row.items():
        trimmed[key] = (value or "").strip()
    trimmed["channel"] = trimmed["channel"].lower()
    return trimmed


def parse_date(text: str) -> str | None:
    """Rule 4: return the date as YYYY-MM-DD HH:MM, or None if it cannot be read."""
    for date_format in INPUT_DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, date_format)
        except ValueError:
            continue
        return parsed.strftime(OUTPUT_DATE_FORMAT)
    return None


def clean_tickets(
    raw_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], int]:
    """Apply the cleaning rules in order.

    Returns (clean_rows, rejected_rows, duplicates_removed).
    Duplicates are counted but not written to the rejected file.
    """
    clean_rows: list[dict[str, str]] = []
    rejected_rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    duplicates_removed = 0

    for raw_row in raw_rows:
        # Rule 1: trim first, so " T1004 " and "T1004" count as the same id.
        row = trim_row(raw_row)

        # Rule 2: keep only the first row for each ticket_id.
        if row["ticket_id"] in seen_ids:
            duplicates_removed += 1
            continue
        seen_ids.add(row["ticket_id"])

        # Rule 3: reject a blank description.
        if row["description"] == "":
            rejected_rows.append({**row, "reason": "blank description"})
            continue

        # Rule 4: convert the date, or reject the row.
        if row["created_at"] == "":
            rejected_rows.append({**row, "reason": "blank date"})
            continue
        converted = parse_date(row["created_at"])
        if converted is None:
            rejected_rows.append(
                {**row, "reason": f"unreadable date: {row['created_at']}"}
            )
            continue
        row["created_at"] = converted

        # Rule 5: unknown employees are kept on purpose (directory returns 404 later).
        clean_rows.append(row)

    return clean_rows, rejected_rows, duplicates_removed


# ---------- Writing output ----------


def write_csv(path: Path, rows: list[dict[str, str]], columns: list[str]) -> None:
    """Write rows to a CSV file, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def print_summary(rows_read: int, duplicates: int, rejected: int, kept: int) -> None:
    """Rule 6: print the cleaning summary."""
    print("Cleaning summary")
    print(f"  Rows read:          {rows_read}")
    print(f"  Duplicates removed: {duplicates}")
    print(f"  Rows rejected:      {rejected}")
    print(f"  Rows kept:          {kept}")


def run(data_dir: Path = DATA_DIR, output_dir: Path = OUTPUT_DIR) -> None:
    """Clean tickets.csv and write the clean and rejected files."""
    # Check the JSON files used by later steps, so a broken file is reported early.
    load_json(data_dir / "sla_rules.json")
    load_json(data_dir / "employees.json")

    raw_rows = read_csv_rows(data_dir / "tickets.csv")
    clean_rows, rejected_rows, duplicates = clean_tickets(raw_rows)

    write_csv(output_dir / "tickets_clean.csv", clean_rows, REQUIRED_COLUMNS)
    write_csv(
        output_dir / "tickets_rejected.csv", rejected_rows, REQUIRED_COLUMNS + ["reason"]
    )
    print_summary(len(raw_rows), duplicates, len(rejected_rows), len(clean_rows))


def main() -> int:
    try:
        run()
    except DataFileError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
