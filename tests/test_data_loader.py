"""Tests for the cleaning rules (plain Python and pandas)."""

from pathlib import Path

import pytest

from app.data_loader import (
    DataFileError,
    clean_tickets,
    parse_date,
    read_csv_rows,
    run,
)
from app.data_loader_pandas import compare_with_plain_python, read_tickets_df


def clean(data_dir: Path) -> tuple[list[dict[str, str]], list[dict[str, str]], int]:
    return clean_tickets(read_csv_rows(data_dir / "tickets.csv"))


def by_id(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {row["ticket_id"]: row for row in rows}


# ---------- Rules 1 to 5 ----------


def test_rule1_trims_text_and_lowercases_channel(data_dir: Path) -> None:
    clean_rows, _, _ = clean(data_dir)
    t1021 = by_id(clean_rows)["T1021"]
    assert t1021["channel"] == "portal"  # was "  PORTAL  "
    assert t1021["subject"] == "Vague"  # was "  Vague  "
    assert t1021["description"] == "It is not working. Please fix."
    assert all(row["channel"] in {"portal", "email", "chat"} for row in clean_rows)


def test_rule2_keeps_first_row_of_duplicate_after_trimming(data_dir: Path) -> None:
    clean_rows, _, duplicates = clean(data_dir)
    assert duplicates == 2
    ids = [row["ticket_id"] for row in clean_rows]
    assert ids.count("T1004") == 1
    # The first T1004 row wins, not the later "  T1004  " row.
    assert by_id(clean_rows)["T1004"]["subject"] == "Office Wi-Fi down"
    assert by_id(clean_rows)["T1007"]["subject"] == "Locked out"


def test_rule3_rejects_blank_description(data_dir: Path) -> None:
    _, rejected, _ = clean(data_dir)
    assert by_id(rejected)["T1018"]["reason"] == "blank description"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-11-02 09:15", "2026-11-02 09:15"),  # already in the target format
        ("02/11/2026 10:40", "2026-11-02 10:40"),  # DD/MM/YYYY: 2 November, not 11 February
        ("31/12/2026 23:59", "2026-12-31 23:59"),  # day > 12 only works as DD/MM
        ("31/11/2026 10:00", None),  # 31 November does not exist
        ("yesterday", None),
        ("2026-11-02", None),  # time is missing
    ],
)
def test_rule4_parse_date(text: str, expected: str | None) -> None:
    assert parse_date(text) == expected


def test_rule4_rejects_unreadable_and_blank_dates(data_dir: Path) -> None:
    _, rejected, _ = clean(data_dir)
    reasons = {tid: row["reason"] for tid, row in by_id(rejected).items()}
    assert reasons["T1019"] == "unreadable date: 31/11/2026 10:00"
    assert reasons["T1020"] == "unreadable date: yesterday"
    assert reasons["T1023"] == "blank date"


def test_rule5_keeps_unknown_employee(data_dir: Path) -> None:
    clean_rows, _, _ = clean(data_dir)
    assert by_id(clean_rows)["T1017"]["employee_id"] == "E1099"


# ---------- Rule 6 and output files ----------


def test_run_prints_summary_and_writes_both_files(
    data_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    run(data_dir, out)
    summary = capsys.readouterr().out
    assert "Rows read:          26" in summary
    assert "Duplicates removed: 2" in summary
    assert "Rows rejected:      4" in summary
    assert "Rows kept:          20" in summary
    assert (out / "tickets_clean.csv").exists()
    rejected_header = (out / "tickets_rejected.csv").read_text(encoding="utf-8").splitlines()[0]
    assert rejected_header.endswith(",reason")


# ---------- Clear errors ----------


def test_missing_file_gives_clear_error(data_dir: Path) -> None:
    (data_dir / "tickets.csv").unlink()
    with pytest.raises(DataFileError, match="Data file not found"):
        run(data_dir, data_dir / "out")


def test_missing_column_gives_clear_error(data_dir: Path) -> None:
    path = data_dir / "tickets.csv"
    text = path.read_text(encoding="utf-8").replace("subject,", "", 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(DataFileError, match="missing required column.*subject"):
        read_csv_rows(path)


def test_broken_json_gives_clear_error(data_dir: Path) -> None:
    (data_dir / "sla_rules.json").write_text('{"P1": ', encoding="utf-8")
    with pytest.raises(DataFileError, match="sla_rules.json is not valid JSON"):
        run(data_dir, data_dir / "out")


def test_regression_row_with_extra_field_gives_clear_error(data_dir: Path) -> None:
    """Regression (review log #7): an extra field used to crash with AttributeError."""
    path = data_dir / "tickets.csv"
    with open(path, "a", encoding="utf-8") as f:
        f.write('T1030,2026-11-10 09:00,E1001,portal,Extra,"Extra field.",open,UNEXPECTED\n')
    with pytest.raises(DataFileError, match="line 28 has more fields than the header"):
        read_csv_rows(path)
    with pytest.raises(DataFileError, match="could not be parsed"):
        read_tickets_df(str(path))


# ---------- pandas version ----------


def test_pandas_cleaner_matches_plain_python() -> None:
    assert compare_with_plain_python() is True
