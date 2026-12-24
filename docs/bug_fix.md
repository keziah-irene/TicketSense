# Bug fix: full workflow

**Bug:** a CSV row with more fields than the header crashed the cleaner.
Found while reviewing AI-generated code ([AI review log](ai_review_log.md) entry 7).

## 1. Reproduce
Added one line to a copy of `tickets.csv` with an extra value at the end:

    T1030,2026-11-10 09:00,E1001,portal,Extra,"Row with an extra field.",open,UNEXPECTED

Running the cleaner on it failed:

    AttributeError: 'list' object has no attribute 'strip'

## 2. Isolate
- The traceback ends in `trim_row()` in `app/data_loader.py`, on `(value or "").strip()`.
- `csv.DictReader` stores extra values under the key `None`, as a **list**, not a string.
- `trim_row()` assumed every value is a string, so `.strip()` fails on that list.
- The pandas version fails differently (`ParserError: Expected 7 fields in line 28, saw 8`), also with no clear message.

## 3. Fix
- `read_csv_rows()` now checks each row for the `None` key and raises
  `DataFileError: tickets.csv line 28 has more fields than the header`.
- `read_tickets_df()` catches pandas' `ParserError` and raises a `DataFileError` too, so both versions fail the same, clear way.
- Normal output is unchanged: 26 read / 2 duplicates / 4 rejected / 20 kept, and pandas still matches.

## 4. Regression test
`tests/test_data_loader.py::test_regression_row_with_extra_field_gives_clear_error`
writes the bad row into a temporary copy of the data and checks that both cleaners raise `DataFileError` with a clear message.
