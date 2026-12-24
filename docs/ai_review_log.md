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
| 11 | LLM client reply conversion (M4) | `LLMReply(content=None, **tokens)` with a dict of token counts | Ran mypy (strict): `arg-type` error, the dict loses the field types | Unclear code | Passed `input_tokens`, `output_tokens`, `cached_tokens` explicitly |
| 12 | Retry test for the LLM client (M4) | Built `openai.RateLimitError` with an `httpx.Response` | mypy: openai 3.x expects `httpx2.Response`; checked `pip show openai` (requires httpx2) | Hallucinated API | Test uses `httpx2.Request`/`Response` |
| 13 | Few-shot prompt `triage_v2` (M4) | Prompt with safety rule "asks for passwords or other secrets" | Live eval: v2 flagged T1006 (stolen password) as `needs_human`; v1 did not | Wrong logic | Chose `triage_v1` as default; v2 kept unchanged (no tuning on the eval set) |
| 14 | pytest suite (M3) | 53 tests for cleaning, status codes, SLA and directory retries | Broke the code on purpose 3 times (retry 404, MM/DD dates, SLA fixed at 24 h); each break made tests fail, then restored | None found | None |
| 15 | Triage tests with a fake LLM (M4) | Tests override `get_llm` with a fake, but `TestClient` start-up still loads the real key from `.env` | Read `lifespan()`: any test that missed the override could call OpenRouter and spend money | Insecure pattern | `conftest.py` blanks `OPENROUTER_API_KEY` before `.env` is read, so no test can use the key |
| 16 | Token estimate before the call (M5) | `estimate_tokens()` using 4 characters per token | Compared the estimate with real `input_tokens` in the usage log: 1,140 vs 1,605 (30% too low) | Wrong logic | Measured 2.8 characters per token, round up; estimate now 1,627 vs 1,605 |
| 17 | Build /ask messages (M5) | Message list built without type hints | mypy (strict): `list[object]` not compatible with `list[dict[str, Any]]` | Unclear code | Added explicit `dict[str, Any]` types |
| 18 | Cost estimate with caching (M5) | `estimate_cost()` prices every input token the same | Cache trial: most /ask input tokens are cache reads, which are priced differently | Missed edge case | Documented as a limitation in `docs/ask_evaluation.md`; cost stays an approximation |
