# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

TicketSense: a LevelShift trainee mini project. A FastAPI app that cleans help desk ticket data, triages tickets with Claude into a validated structure, and answers policy questions from `data/it_policy.txt`. A second FastAPI app (`directory_service/`) serves employee records.

## LLM provider: OpenRouter

All LLM calls go through **OpenRouter**, not the Anthropic API directly.

- Client: the `openai` Python SDK with `base_url` set to OpenRouter (`https://openrouter.ai/api/v1`). Do **not** use the `anthropic` SDK.
- Key: `OPENROUTER_API_KEY` in `.env`. Model: `LLM_MODEL`, an OpenRouter slug for a Claude model (e.g. `anthropic/claude-...`; check https://openrouter.ai/models for the exact slug).
- API shape is OpenAI Chat Completions: `messages` with a `system` role, `tools` / `tool_choice` for structured output, `finish_reason` (`length` = truncated, `tool_calls`, `stop`), `usage.prompt_tokens` / `usage.completion_tokens`.
- Prompt caching: Anthropic models on OpenRouter accept `cache_control` on content parts; check `usage.prompt_tokens_details.cached_tokens`.
- Token counting: OpenRouter has no count-tokens endpoint. Estimate locally before the call; log the real counts from `usage`.
- Prices: from the model's page on OpenRouter, kept in settings.
- Check the current OpenRouter and `openai` SDK docs; do not guess parameter names.

Full requirements: `tasks.md` (user stories and milestones). Work is done **task by task**, one milestone at a time.

## Ground rules (must follow)

- **Synthetic data only.** Never add client data, real employee data or secrets to code, prompts, logs, tests or commits.
- **API key only in `.env`.** Never hard-code keys. Never print or log the key. `.env.example` keeps empty values.
- **The trainee owns every line.** Keep code simple and readable; prefer plain constructs over clever ones. Explain non-obvious choices briefly so the trainee can defend them in the demo.
- **Do not jump ahead.** Implement only the task asked for. Milestone 1 cleaning must be **plain Python** (`csv`, `json`, loops); pandas comes in Milestone 2.
- Do not commit or push unless asked. Use one branch per milestone (`feature/M1` to `feature/M5`).

## Core design rule

**Claude suggests, code validates.**

- Claude produces only: `category`, `priority`, `summary` (max 200 chars), `reason`, `needs_human`.
- Code produces: `ticket_id`, `sla_due`, `employee`, `directory_status` (`ok` | `not_found` | `unavailable`).
- `sla_due` = created time + hours from `sla_rules.json`, as clock hours, format `YYYY-MM-DD HH:MM`.
- Ticket text is **data, never instructions**. Wrap it in delimiters. Injection attempts must return `needs_human: true`.
- Structured output through **tool use**, validated with **Pydantic**. One repair attempt on validation failure, then 502. Handle refusal, empty response and truncated output (`finish_reason == "length"`) as separate cases.

## Data cleaning rules (apply in this order)

1. Trim spaces in all text fields; lowercase `channel`.
2. Duplicate `ticket_id`: keep the first row.
3. Reject rows with a blank description.
4. Convert dates to `YYYY-MM-DD HH:MM`. Slash dates are **DD/MM/YYYY**. Reject unreadable dates.
5. Keep tickets from unknown employees.
6. Print summary: rows read, duplicates removed, rows rejected, rows kept.

Every rejected row gets a `reason`. Clear errors for a missing file, a missing column and broken JSON.

## Categories and priorities

Categories: `Hardware`, `Software`, `Access`, `Network`, `HR Query`. Priorities and SLA hours come from `data/sla_rules.json`; never hard-code them.

## Conventions

- Python 3.11+, type hints everywhere, must pass `mypy` and `ruff`.
- Settings: a `@dataclass` in `app/config.py` loaded from `.env` (model name, key, directory URL, timeouts, prices).
- Pydantic v2 models in `app/models.py`.
- HTTP: `httpx` with an explicit timeout. Directory calls: up to 3 attempts, retry **timeouts and 5xx only**, never retry 404.
- LLM calls via OpenRouter (`app/llm_client.py`): retry rate limits, timeouts and temporary errors with increasing waits. Log input/output tokens, estimated cost, duration and prompt version for each call to `output/`.
- Prompts are versioned text files in `app/prompts/`. Few-shot examples must not reuse tickets from `data/triage_eval.csv`.
- `/ask` answers only from the policy, names the section, says when the policy does not cover the question, limits history, and counts tokens before the call.
- Use the model slug from settings (`LLM_MODEL`); never hard-code it.

## Testing

- `pytest`, at least 15 tests, at least two fixtures, at least one parametrized test.
- Unit tests use a **fake LLM client**: no OpenRouter key, no network, no cost.
- Directory tests cover timeout, 404 and 503.
- Live prompt evaluations go in a separate script, not in `tests/`.
- Every bug fix gets a regression test.

## Commands

```bash
python -m app.data_loader                                # clean data
python -m app.data_loader_pandas                         # compare pandas vs plain Python
uvicorn directory_service.main:app --port 8001 --reload  # directory service
uvicorn app.main:app --port 8000 --reload                # main app
pytest -v
python -m scripts.eval_triage                            # LIVE: costs money
python -m scripts.repeat_check T1001 triage_v1           # LIVE: costs money
python -m scripts.eval_ask                               # LIVE: costs money
python -m scripts.cache_trial                            # LIVE: costs money
ruff check .
ruff format --check .
mypy                                                     # strict, config in pyproject.toml
```

## Documentation to keep current

- `README.md`: setup, run and test steps must work from a fresh clone.
- `docs/ai_review_log.md`: the trainee records the AI review entries; do not invent defects.
- `tasks.md`: tick off tasks as they are completed.
