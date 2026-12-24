# AI Review Log

Record of AI-generated code and how it was reviewed. At least five entries; at least three must show a change made after review.

Defect types: hallucinated API, outdated syntax, missed edge case, insecure pattern, wrong logic, unclear code.

| # | Prompt used | What AI gave | What you checked | Defect type | What you changed |
|---|-------------|--------------|------------------|-------------|------------------|
| 1 | Create folder structure from the brief | Folders + empty files, plus `__init__.py` and `.gitkeep` | Compared with brief's suggested structure | None found | None |
| 2 | Switch docs to OpenRouter | Updated README, CLAUDE.md, tasks, concept note | Read diffs; noted no token-count or batch API on OpenRouter | None found | None |
| 3 | Create synthetic starter data | 7 files in `data/` | Parsed every CSV/JSON; checked no real names/secrets; expected clean result 26 read / 2 dup / 4 rejected / 20 kept | None found | None |
| 4 | Write the plain Python cleaner (`app/data_loader.py`) | Cleaning rules 1–6, output files, `DataFileError` for missing file / column / broken JSON | Ran it: 26 read / 2 dup / 4 rejected / 20 kept; checked each rejected row; tested the 3 error cases on copies of the data | None found | None |
| 5 | Write the debugger note for T1019 | Note quoting `ValueError: day is out of range for month` | Ran the `strptime` call myself; real message is `day 31 must be in range 1..30 for month 11 in year 2026` | Hallucinated API (wrong error text) | Corrected the message in `docs/debugger_note.md` |
| 6 | Build `TicketStore` class (M2) | Method named `list()` | Read the class: inside it, `list` hides the built-in used in `-> list[Ticket]` hints; mypy flags this | Unclear code | Renamed to `list_tickets()` |
| 7 | Plain Python cleaner (M1) | `trim_row()` calls `.strip()` on every value | Added a row with an extra field: crashed with `AttributeError: 'list' object has no attribute 'strip'` | Missed edge case | `read_csv_rows()` raises `DataFileError` naming the line; pandas version catches `ParserError` the same way |
| 8 | Load tickets into the API (M2) | `TicketStore.from_csv()` validates every row | Added a row with channel `phone`: `ValidationError` stopped the whole app starting | Missed edge case | Skip the invalid row with a warning; the other tickets still load |
| 9 | Directory client (M2) | `Employee.model_validate(response.json())` on any 200 | Fake server returned 200 with an HTML body: `JSONDecodeError` crash | Missed edge case | Catch `ValueError`, return `unavailable` (no retry) |
| 10 | Enums for status, channel and simulate (M2) | `class TicketStatus(str, Enum)` (also `Channel`, `Simulate`) | Ran `ruff check`: UP042, Python 3.11+ has `enum.StrEnum` for this | Outdated syntax | Switched to `StrEnum`; ran mypy and the 53 tests again |
