# Debugger trace: one failing row

Screenshot: `docs/debugger_screenshot.png` (to be added)

**Row traced:** T1019, `created_at = "31/11/2026 10:00"`. Breakpoint on `return None` in `parse_date()` ([app/data_loader.py](../app/data_loader.py)), run with the "Clean data (app.data_loader)" config.

**Explanation:**
1. `datetime.strptime` raised `ValueError: day is out of range for month` because November has only 30 days; the ISO format also failed, so both tries hit `except ValueError: continue`.
2. `parse_date()` returned `None`, so `clean_tickets()` wrote the row to `tickets_rejected.csv` with reason `unreadable date: 31/11/2026 10:00` instead of crashing.
