"""Clean the raw ticket data with pandas (Milestone 2).

Same rules, same order and same output as the plain Python version in
app/data_loader.py. Run this module to compare the two:
    python -m app.data_loader_pandas
"""

import sys

import pandas as pd

from app.data_loader import (
    DATA_DIR,
    INPUT_DATE_FORMATS,
    OUTPUT_DATE_FORMAT,
    REQUIRED_COLUMNS,
    DataFileError,
    clean_tickets,
    read_csv_rows,
)


def read_tickets_df(path: str) -> pd.DataFrame:
    """Read tickets.csv with every value as text; blanks stay as "" (not NaN)."""
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    except FileNotFoundError:
        raise DataFileError(f"Data file not found: {path}") from None
    except pd.errors.ParserError as err:
        raise DataFileError(f"tickets.csv could not be parsed: {str(err).strip()}") from None
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise DataFileError(f"tickets.csv is missing required column(s): {', '.join(missing)}")
    return df


def parse_dates(dates: pd.Series) -> pd.Series:
    """Try each accepted format; values no format can read become NaT."""
    parsed = pd.Series(pd.NaT, index=dates.index, dtype="datetime64[ns]")
    for date_format in INPUT_DATE_FORMATS:
        attempt = pd.to_datetime(dates, format=date_format, errors="coerce")
        parsed = parsed.fillna(attempt)
    return parsed


def clean_tickets_df(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Apply the cleaning rules. Returns (clean_df, rejected_df, duplicates_removed)."""
    # Rule 1: trim every text column, lowercase channel.
    df = df[REQUIRED_COLUMNS].apply(lambda col: col.str.strip())
    df["channel"] = df["channel"].str.lower()

    # Rule 2: keep the first row for each ticket_id.
    is_duplicate = df.duplicated(subset="ticket_id", keep="first")
    duplicates_removed = int(is_duplicate.sum())
    df = df[~is_duplicate].copy()

    # Rules 3 and 4: give each failing row a reason (first failing rule wins).
    df["reason"] = ""
    blank_description = df["description"] == ""
    df.loc[blank_description, "reason"] = "blank description"

    parsed = parse_dates(df["created_at"])
    still_ok = df["reason"] == ""
    blank_date = still_ok & (df["created_at"] == "")
    unreadable = still_ok & ~blank_date & parsed.isna()
    df.loc[blank_date, "reason"] = "blank date"
    df.loc[unreadable, "reason"] = "unreadable date: " + df.loc[unreadable, "created_at"]

    # Rule 5: unknown employees are kept (no filter on employee_id).
    rejected = df[df["reason"] != ""]
    clean = df[df["reason"] == ""].drop(columns="reason")
    clean["created_at"] = parsed[clean.index].dt.strftime(OUTPUT_DATE_FORMAT)
    return clean.reset_index(drop=True), rejected.reset_index(drop=True), duplicates_removed


def compare_with_plain_python() -> bool:
    """Run both cleaners on data/tickets.csv and report whether the results match."""
    path = DATA_DIR / "tickets.csv"
    plain_clean, plain_rejected, plain_dups = clean_tickets(read_csv_rows(path))
    pd_clean, pd_rejected, pd_dups = clean_tickets_df(read_tickets_df(str(path)))

    checks = {
        "clean rows": plain_clean == pd_clean.to_dict(orient="records"),
        "rejected rows": plain_rejected == pd_rejected.to_dict(orient="records"),
        "duplicates removed": plain_dups == pd_dups,
    }
    for name, ok in checks.items():
        print(f"  {name:<20} {'match' if ok else 'DIFFERENT'}")
    print(
        f"  pandas: {len(pd_clean) + len(pd_rejected) + pd_dups} read, {pd_dups} duplicates, "
        f"{len(pd_rejected)} rejected, {len(pd_clean)} kept"
    )
    return all(checks.values())


if __name__ == "__main__":
    print("Comparing plain Python and pandas cleaners")
    sys.exit(0 if compare_with_plain_python() else 1)
