# AI Review Log

Record of AI-generated code and how it was reviewed. At least five entries; at least three must show a change made after review.

Defect types: hallucinated API, outdated syntax, missed edge case, insecure pattern, wrong logic, unclear code.

| # | Prompt used | What AI gave | What you checked | Defect type | What you changed |
|---|-------------|--------------|------------------|-------------|------------------|
| 1 | Create folder structure from the brief | Folders + empty files, plus `__init__.py` and `.gitkeep` | Compared with brief's suggested structure | None found | None |
| 2 | Switch docs to OpenRouter | Updated README, CLAUDE.md, tasks, concept note | Read diffs; noted no token-count or batch API on OpenRouter | None found | None |
| 3 | Create synthetic starter data | 7 files in `data/` | Parsed every CSV/JSON; checked no real names/secrets; expected clean result 26 read / 2 dup / 4 rejected / 20 kept | None found | None |
| 4 | Write the plain Python cleaner (`app/data_loader.py`) | Cleaning rules 1–6, output files, `DataFileError` for missing file / column / broken JSON | Ran it: 26 read / 2 dup / 4 rejected / 20 kept; checked each rejected row; tested the 3 error cases on copies of the data | None found | None |
| 5 | Debugger trace of a failing row | `launch.json` config + note in `docs/debugger_note.md` | Stepped through T1019 in `parse_date()` to the `ValueError` | None found | None |
