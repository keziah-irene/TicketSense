# TicketSense: Tasks

Progress tracker built from the project brief (section 3: user stories, section 5: milestones). Tick each box when it is done and reviewed.

## Milestone 1: Set up and clean the data (Topics 1, 2)

Branch: `feature/M1`

- [x] Set up Python, VS Code, Git, Claude Code and a virtual environment
- [x] Create the Git repository and README
- [x] Add `.gitignore` (including `.env`) and `.env.example` with empty values
- [x] Create the synthetic starter files in `data/` (no starter folder was supplied)
- [x] Write the cleaning logic in **plain Python** (functions, lists, dicts, loops, `csv`, `json`)
- [x] Write `output/tickets_clean.csv` and `output/tickets_rejected.csv` (with a reason column)
- [x] Raise clear errors for a missing file, a missing column and broken JSON
- [x] Trace one failing row with the VS Code debugger; save a screenshot and a two-line explanation of the traceback

**Checkpoint:** both output files are created, and I can explain every rejected row.

---

## Milestone 2: Structure, models and APIs (Topics 3, 4)

Branch: `feature/M2`

- [x] Organise the code into modules and a package, with type hints throughout
- [x] Settings dataclass in `app/config.py` (reads `.env`)
- [x] Pydantic models for tickets and responses in `app/models.py`
- [x] At least one class with a clear responsibility (e.g. ticket store, directory client)
- [x] Rebuild the cleaning step in **pandas**; confirm it gives the same result as the plain Python version
- [x] Ticket endpoints
  - [x] `GET /health` → 200
  - [x] `GET /tickets` with optional status filter → 200, 422
  - [x] `GET /tickets/{id}` → 200, 404
  - [x] `POST /tickets` → 201, 422
- [x] Directory service (`directory_service/main.py`)
  - [x] `GET /employees/{id}` reads `employees.json` → 200, 404
  - [x] `simulate=slow` option
  - [x] `simulate=error` option → 503
- [x] Check both apps in the automatic docs page (`/docs`)
- [x] Directory client with httpx: timeout, up to 3 attempts, retry timeouts and 5xx, **no retry on 404**
- [x] One branch per milestone; Claude Code drafts commit messages and the PR description, then I edit them

**Checkpoint:** the endpoints return the right status codes, and at least one pull request has been reviewed by a peer.

---

## Milestone 3: Test and review (Topic 5)

Branch: `feature/M3`

- [x] At least 15 pytest tests
  - [x] At least two fixtures
  - [x] At least one parametrized test
- [x] Coverage
  - [x] Cleaning rules
  - [x] Endpoint status codes
  - [x] SLA calculation
  - [x] Directory timeout
  - [x] Directory 404
  - [x] Directory 503
- [x] Run `ruff` and `mypy`; fix the findings or explain any that remain in the README
- [x] AI review log with at least five entries (at least three showing a change made after review)
- [x] Fix one real bug through the full workflow: reproduce, isolate, fix, add a regression test

**Checkpoint:** all tests pass from a fresh clone by following the README.

---

## Milestone 4: Claude triage (Topics 6, 7, 8)

Branch: `feature/M4`

- [x] Call Claude through OpenRouter (`openai` SDK, Chat Completions) with a system prompt and user message; read the model slug and key from settings
- [x] `triage_v1.txt`: clear instructions and delimiters around the ticket text
- [x] `triage_v2.txt`: few-shot examples and step-by-step guidance (examples kept separate from the eval tickets)

- [x] Run both versions on `triage_eval.csv`; save the results; state which version was chosen and why (skip fields marked `any`)
- [x] Repeat one ticket five times and note any variation; compare two temperature settings if the model supports it

- [x] Structured output through tool use, validated with Pydantic
- [x] On a validation failure, send the error back for one repair attempt
- [x] If the repair fails, return 502 with a clear message
- [x] Handle refusals, empty responses and truncated output separately

- [x] Code calculates `sla_due`, `employee` and `directory_status` (`ok` / `not_found` / `unavailable`)
- [x] Treat ticket text as data; test the two tickets that contain instructions to the AI
- [x] Log tokens, estimated cost, time taken and prompt version for each call

**Checkpoint:** the chosen prompt matches at least 8 of the 10 scored tickets on both category and priority, and flags T1011 and T1016 for a person.

---

## Milestone 5: The /ask assistant (Topic 9)

Branch: `feature/M5`

- [x] Place the policy in the prompt and connect Claude to `/ask` (`ask_v1.txt`)
- [x] Accept `question`, `history` and `stream`
- [x] Limit the history sent to Claude
- [x] Count tokens before the call (local estimate; OpenRouter has no count-tokens endpoint)
- [x] Handle rate limits, timeouts and temporary errors with increasing waits between retries
- [x] Log input tokens, output tokens, estimated cost, time taken and prompt version for each call
- [x] Keep prices in settings, taken from the model's pricing on OpenRouter
- [x] `GET /usage` shows total calls, tokens and estimated cost
- [x] Try prompt caching on the policy text; record what the usage fields show ("not cached" is a valid finding)
- [x] Run all eight questions in `ask_eval.csv` and record the results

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
