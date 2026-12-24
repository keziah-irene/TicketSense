# TicketSense

An AI help desk assistant built with Python, FastAPI and Claude (accessed through [OpenRouter](https://openrouter.ai)).

TicketSense cleans raw help desk ticket data, uses Claude to triage each ticket into a validated structure, and answers employee questions from a single IT policy file. **Claude suggests, the code validates**, and unclear or suspicious tickets are sent to a person.

> LevelShift trainee mini project. Only the supplied synthetic data is used.

---

## Features

| Story | Feature |
|-------|---------|
| US1 | Data loader cleans `tickets.csv` into `tickets_clean.csv` and `tickets_rejected.csv` (with a reason for each rejected row) |
| US2 | List, view and create tickets through the REST API |
| US3 | Claude triage returns category, priority, summary and reason; the code calculates the SLA due time |
| US4 | Vague tickets and prompt-injection attempts return `needs_human: true` |
| US5 | Employee details come from a separate directory service; triage still works when it is slow or down |
| US6 | `/ask` answers only from `it_policy.txt`, names the section, and says when the policy does not cover the question |
| US7 | `/ask` supports follow-up questions (history) and streaming |
| US8 | Every Claude call logs tokens, estimated cost, time taken and prompt version; `/usage` shows the totals |

---

## Project structure

```
TicketSense/
├── app/                    Main FastAPI application
│   ├── main.py             API routes
│   ├── models.py           Pydantic models
│   ├── config.py           Settings dataclass (reads .env)
│   ├── data_loader.py      Ticket cleaning (plain Python)
│   ├── data_loader_pandas.py Ticket cleaning (pandas) + comparison with plain Python
│   ├── ticket_store.py     In-memory ticket store (TicketStore class)
│   ├── sla.py              SLA due time from sla_rules.json
│   ├── directory_client.py httpx client for the directory service
│   ├── llm_client.py       OpenRouter client (openai SDK), retries, usage logging
│   ├── triage.py           Ticket triage logic
│   ├── ask.py              Policy Q&A logic
│   └── prompts/            Versioned prompts (triage_v1, triage_v2, ask_v1)
├── directory_service/      Second FastAPI app: employee directory
├── data/                   Synthetic starter files
├── output/                 Cleaned data, usage log, prompt test results
├── scripts/                Live prompt evaluations (call OpenRouter, cost money)
├── tests/                  pytest suite (uses a fake LLM client)
├── docs/                   AI review log, concept note, screenshots
├── pyproject.toml          pytest, ruff and mypy settings
├── requirements.txt        Pinned dependencies
├── tasks.md                User stories and milestone checklist
├── CLAUDE.md               Project rules for Claude Code
└── .env.example            Settings template (empty values)
```

---

## Prerequisites

- Python 3.11 or later
- Git
- An OpenRouter API key from https://openrouter.ai/keys (needed only for live LLM calls, not for the tests)

---

## Setup

```bash
git clone https://github.com/keziah-irene/TicketSense.git
cd TicketSense

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Create your environment file and fill in the values:

```bash
cp .env.example .env              # macOS / Linux
Copy-Item .env.example .env       # Windows (PowerShell)
```

Empty values use the defaults in `app/config.py`. The tests need no `.env` at all.

| Variable | Purpose |
|----------|---------|
| `OPENROUTER_API_KEY` | Your OpenRouter API key. Never commit it. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` |
| `LLM_MODEL` | OpenRouter model slug for a Claude model; this project uses `anthropic/claude-haiku-5.5` (see https://openrouter.ai/models) |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_ATTEMPTS` | Per-call timeout (default `30`) and attempts (default `3`) |
| `TRIAGE_PROMPT_VERSION` | `triage_v1` (default, chosen after evaluation) or `triage_v2` |
| `ASK_MAX_HISTORY_MESSAGES` | Earlier messages sent to Claude by `/ask` (default `6`) |
| `DIRECTORY_BASE_URL` | Directory service URL (default `http://localhost:8001`) |
| `DIRECTORY_TIMEOUT_SECONDS` | Timeout per directory call (default `2.0`) |
| `DIRECTORY_MAX_ATTEMPTS` | Attempts per directory call (default `3`) |
| `PRICE_INPUT_PER_MTOK` / `PRICE_OUTPUT_PER_MTOK` | Prices in USD per million tokens, from the model's page on OpenRouter |

---

## Run

**1. Clean the data**

```bash
python -m app.data_loader
```

Writes `output/tickets_clean.csv` and `output/tickets_rejected.csv`, and prints a summary of rows read, duplicates removed, rows rejected and rows kept.

To confirm the pandas version gives the same result:

```bash
python -m app.data_loader_pandas
```

**2. Start the directory service** (terminal 1)

```bash
uvicorn directory_service.main:app --port 8001 --reload
```

**3. Start the main app** (terminal 2)

```bash
uvicorn app.main:app --port 8000 --reload
```

The main app loads and cleans `data/tickets.csv` at start-up. Tickets created with `POST /tickets` are kept in memory only and are lost on restart.

**4. Try it** (the triage and `/ask` calls use OpenRouter and cost a little)

Triage a normal ticket, then a ticket that tries to instruct the AI (expect `needs_human: true`):

```bash
curl -X POST http://localhost:8000/tickets/T1007/triage
curl -X POST http://localhost:8000/tickets/T1016/triage
```

Stop the directory service (Ctrl+C in terminal 1) and triage again: the reply is still 200, with `employee: null` and `directory_status: "unavailable"`.

Ask a question, then a follow-up, with streaming:

```bash
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "How do I request new software?"}'
curl -N -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "How long does that take?", "stream": true, "history": [{"role": "user", "content": "How do I request new software?"}, {"role": "assistant", "content": "Use the help desk portal (Section 6)."}]}'
curl http://localhost:8000/usage
```

Interactive API docs:
- Main app: http://localhost:8000/docs
- Directory service: http://localhost:8001/docs

---

## API endpoints

### Main app

| Method | Path | Purpose | Status codes |
|--------|------|---------|--------------|
| GET | `/health` | Confirms the app is running | 200 |
| GET | `/tickets` | Lists tickets, optional `status` filter | 200, 422 |
| GET | `/tickets/{id}` | Shows one ticket | 200, 404 |
| POST | `/tickets` | Creates a ticket | 201, 422 |
| POST | `/tickets/{id}/triage` | Triages one ticket with Claude (optional `prompt_version`) | 200, 404, 502 |
| POST | `/ask` | Answers from `it_policy.txt`. Body: `question`, optional `history`, `stream` | 200, 422, 502 |
| GET | `/usage` | Total calls, tokens, cached tokens and estimated cost, per prompt version | 200 |

### Directory service

| Method | Path | Purpose | Status codes |
|--------|------|---------|--------------|
| GET | `/employees/{id}` | Returns one employee from `employees.json` | 200, 404 |
| GET | `/employees/{id}?simulate=slow` | Responds slowly, to test timeouts | 200 |
| GET | `/employees/{id}?simulate=error` | Fails, to test retries | 503 |

---

## Test and quality checks

The unit tests use a fake LLM client. They need no OpenRouter key and cost nothing.

```bash
pytest -v
ruff check .
ruff format --check .
mypy
```

Live prompt evaluations call OpenRouter and cost money, so they are kept separate from the unit tests (which never use the key). Results are saved to `output/`:

```bash
python -m scripts.eval_triage                      # triage_v1 vs triage_v2 on triage_eval.csv
python -m scripts.repeat_check T1001 triage_v1     # 5 runs at temperature 0 and 1
python -m scripts.eval_ask                         # the 8 questions in ask_eval.csv
python -m scripts.cache_trial                      # prompt caching trial
```

Results are in [docs/prompt_evaluation.md](docs/prompt_evaluation.md) (triage) and [docs/ask_evaluation.md](docs/ask_evaluation.md) (/ask, caching, token counting). Every LLM call is logged to `output/usage_log.jsonl` (tokens, estimated cost, time, prompt version).

### Remaining lint / type findings

None. `ruff check`, `ruff format --check` and `mypy` (strict mode) all pass. Settings are in `pyproject.toml`.

Fixed along the way: three `str, Enum` classes changed to `StrEnum` (ruff UP042), over-long lines, and mypy type errors in the LLM client and `/ask` (see the AI review log).

---

## Known limitations

- Tickets created with `POST /tickets` live in memory only.
- `/ask` sets `covered: false` only when the answer uses the exact sentence the prompt asks for ("The policy does not cover this."), and lists every "Section N" the answer names without checking it exists. See AI review log entries 19 and 21.
- A streamed `/ask` answer that reaches the length limit cannot become a 502 (the 200 is already sent), so it ends with "[Answer cut off: the length limit was reached.]".
- Token counts before a call are local estimates (OpenRouter has no count-tokens endpoint); costs are estimates from the prices in settings.

---

## Documentation

- [docs/ai_review_log.md](docs/ai_review_log.md): review of AI-generated code
- [docs/prompt_evaluation.md](docs/prompt_evaluation.md): triage prompt comparison, repeat check, choice
- [docs/ask_evaluation.md](docs/ask_evaluation.md): /ask results, caching trial, token estimate
- [docs/concept_note.md](docs/concept_note.md): design choices (prompting vs RAG, model choice, caching, batch)
- [docs/debugger_note.md](docs/debugger_note.md): VS Code debugger trace of one failing row
- [docs/bug_fix.md](docs/bug_fix.md): one bug fixed through reproduce, isolate, fix, regression test
- [tasks.md](tasks.md): user stories and milestone checklist

---

## Security

- The API key lives only in `.env`, which is listed in `.gitignore`.
- `.env.example` is committed with empty values.
- Only the supplied synthetic data is used. No client data, employee data or secrets go into prompts, files or commits.
