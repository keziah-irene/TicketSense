# TicketSense: Tasks

Progress tracker built from the project brief (section 3: user stories, section 5: milestones). Tick each box when it is done and reviewed.

## Milestone 1: Set up and clean the data (Topics 1, 2)

Branch: `milestone-1`

- [x] Set up Python, VS Code, Git, Claude Code and a virtual environment
- [x] Create the Git repository and README
- [x] Add `.gitignore` (including `.env`) and `.env.example` with empty values
- [x] Create the synthetic starter files in `data/` (no starter folder was supplied)
- [ ] Complete one prompt, generate, run and review cycle with Claude Code; record it in `docs/ai_review_log.md`
- [ ] Write the cleaning logic in **plain Python** (functions, lists, dicts, loops, `csv`, `json`)
  - [ ] Rule 1: trim spaces in all text fields; lowercase `channel`
  - [ ] Rule 2: duplicate `ticket_id`, keep the first row
  - [ ] Rule 3: reject rows with a blank description
  - [ ] Rule 4: convert dates to `YYYY-MM-DD HH:MM` (slash dates are DD/MM/YYYY); reject unreadable dates
  - [ ] Rule 5: keep tickets from unknown employees
  - [ ] Rule 6: print summary (rows read, duplicates removed, rows rejected, rows kept)
- [ ] Write `output/tickets_clean.csv` and `output/tickets_rejected.csv` (with a reason column)
- [ ] Raise clear errors for a missing file, a missing column and broken JSON
- [ ] Trace one failing row with the VS Code debugger; save a screenshot and a two-line explanation of the traceback

**Checkpoint:** both output files are created, and I can explain every rejected row.

---

## Milestone 2: Structure, models and APIs (Topics 3, 4)

Branch: `milestone-2`

- [ ] Organise the code into modules and a package, with type hints throughout
- [ ] Settings dataclass in `app/config.py` (reads `.env`)
- [ ] Pydantic models for tickets and responses in `app/models.py`
- [ ] At least one class with a clear responsibility (e.g. ticket store, directory client)
- [ ] Rebuild the cleaning step in **pandas**; confirm it gives the same result as the plain Python version
- [ ] Ticket endpoints
  - [ ] `GET /health` → 200
  - [ ] `GET /tickets` with optional status filter → 200, 422
  - [ ] `GET /tickets/{id}` → 200, 404
  - [ ] `POST /tickets` → 201, 422
- [ ] Directory service (`directory_service/main.py`)
  - [ ] `GET /employees/{id}` reads `employees.json` → 200, 404
  - [ ] `simulate=slow` option
  - [ ] `simulate=error` option → 503
- [ ] Check both apps in the automatic docs page (`/docs`)
- [ ] Directory client with httpx: timeout, up to 3 attempts, retry timeouts and 5xx, **no retry on 404**
- [ ] One branch per milestone; Claude Code drafts commit messages and the PR description, then I edit them

**Checkpoint:** the endpoints return the right status codes, and at least one pull request has been reviewed by a peer.

---

## Milestone 3: Test and review (Topic 5)

Branch: `milestone-3`

- [ ] At least 15 pytest tests
  - [ ] At least two fixtures
  - [ ] At least one parametrized test
- [ ] Coverage
  - [ ] Cleaning rules
  - [ ] Endpoint status codes
  - [ ] SLA calculation
  - [ ] Directory timeout
  - [ ] Directory 404
  - [ ] Directory 503
- [ ] Run `ruff` and `mypy`; fix the findings or explain any that remain in the README
- [ ] AI review log with at least five entries (at least three showing a change made after review)
- [ ] Fix one real bug through the full workflow: reproduce, isolate, fix, add a regression test

**Checkpoint:** all tests pass from a fresh clone by following the README.

---

## Milestone 4: Claude triage (Topics 6, 7, 8)

Branch: `milestone-4`

- [ ] Call Claude through OpenRouter (`openai` SDK, Chat Completions) with a system prompt and user message; read the model slug and key from settings
- [ ] `triage_v1.txt`: clear instructions and delimiters around the ticket text
- [ ] `triage_v2.txt`: few-shot examples and step-by-step guidance (examples kept separate from the eval tickets)
- [ ] Run both versions on `triage_eval.csv`; save the results; state which version was chosen and why (skip fields marked `any`)
- [ ] Repeat one ticket five times and note any variation; compare two temperature settings if the model supports it
- [ ] Structured output through tool use, validated with Pydantic
- [ ] On a validation failure, send the error back for one repair attempt
- [ ] If the repair fails, return 502 with a clear message
- [ ] Handle refusals, empty responses and truncated output separately
- [ ] Code calculates `sla_due`, `employee` and `directory_status` (`ok` / `not_found` / `unavailable`)
- [ ] Treat ticket text as data; test the two tickets that contain instructions to the AI
- [ ] Log tokens, estimated cost, time taken and prompt version for each call

**Checkpoint:** the chosen prompt matches at least 8 of the 10 scored tickets on both category and priority, and flags T1011 and T1016 for a person.

---

## Milestone 5: The /ask assistant (Topic 9)

Branch: `milestone-5`

- [ ] Place the policy in the prompt and connect Claude to `/ask` (`ask_v1.txt`)
- [ ] Accept `question`, `history` and `stream`
- [ ] Limit the history sent to Claude
- [ ] Count tokens before the call (local estimate; OpenRouter has no count-tokens endpoint)
- [ ] Handle rate limits, timeouts and temporary errors with increasing waits between retries
- [ ] Log input tokens, output tokens, estimated cost, time taken and prompt version for each call
- [ ] Keep prices in settings, taken from the model's pricing on OpenRouter
- [ ] `GET /usage` shows total calls, tokens and estimated cost
- [ ] Try prompt caching on the policy text; record what the usage fields show ("not cached" is a valid finding)
- [ ] Run all eight questions in `ask_eval.csv` and record the results

**Checkpoint:** streaming and follow-up questions work, and at least 7 of the 8 questions show the expected behaviour.

> Testing note: unit tests must use a fake LLM client and run without an OpenRouter key, at no cost. Live prompt tests go in a separate script.

---

## Written evidence

- [ ] `docs/ai_review_log.md`: at least 5 entries, at least 3 with a change after review
- [ ] Code review checklist applied
- [ ] `docs/concept_note.md`: up to one page, final version
- [ ] Debugger screenshot and two-line explanation

## Submission

- [ ] Git repository link with branch and pull request history
- [ ] README with setup, run and test steps
- [ ] Cleaned and rejected ticket files
- [ ] Prompt test results for both triage versions and `/ask`
- [ ] AI review log, debugger screenshot and concept note
- [ ] Screenshot of passing pytest, ruff and mypy runs

## Must-pass checks

- [ ] No secret in the repository or its Git history
- [ ] Only synthetic data used
- [ ] The project runs from a fresh clone by following the README
- [ ] I can explain any part of the code when asked

## Demo rehearsal (10 minutes)

- [ ] Clean the data
- [ ] Triage a normal ticket
- [ ] Triage an injection ticket
- [ ] Stop the directory service and triage again
- [ ] Ask a policy question with a follow-up
- [ ] Show usage
- [ ] Be ready for one small live code change
