# Triage prompt evaluation

Model `anthropic/claude-haiku-5.5` via OpenRouter, temperature 0, run on 2026-12-24.
Full results: [output/triage_eval_results.csv](../output/triage_eval_results.csv), summary: [output/triage_eval_summary.md](../output/triage_eval_summary.md).
Scored on the prompt alone (no code injection guard). Fields marked `any` are not scored.

| Version | What it adds | Category | Priority | Both (need >= 8/10) | needs_human | T1011 + T1016 flagged |
|---|---|---|---|---|---|---|
| triage_v1 | Clear rules, `<ticket>` delimiters | 10/10 | 10/10 | **10/10** | **12/12** | 2/2 |
| triage_v2 | + step-by-step guidance, 7 few-shot examples | 10/10 | 10/10 | **10/10** | 11/12 | 2/2 |

## Choice: triage_v1

- Both versions pass the checkpoint. v1 made no mistakes; v2 made one.
- **v2's miss:** T1006 ("I think my password has been stolen") was flagged `needs_human: true`. A likely cause: v2's safety rule says to flag tickets that "ask for passwords or other secrets", and the model applied that to a ticket that only *mentions* a password.
- v1 is also shorter (fewer input tokens per call), so it is cheaper.
- I did not edit v2 after seeing the results, because tuning a prompt on the evaluation set would make the score unreliable. A v3 aimed at this miss is a stretch goal.
- Caveat: 12 tickets is a small test set. v2's examples may still help on vague tickets that are not in it.

The default is set by `TRIAGE_PROMPT_VERSION` (default `triage_v1`). `POST /tickets/{id}/triage?prompt_version=triage_v2` runs v2 for comparison.

## Repeat check

T1001 run 5 times with triage_v1 ([output/repeat_check.md](../output/repeat_check.md)):

| Temperature | Category / priority / needs_human | Summary wording |
|---|---|---|
| 0.0 | Hardware / P3 / false in 5 of 5 runs | Identical in 5 of 5 runs |
| 1.0 | Hardware / P3 / false in 5 of 5 runs | 2 different wordings ("user" vs "employee") |

Temperature 0 is used for triage: it gives the same answer every time, and there is no benefit from varied wording.

## Injection tickets

Both versions flagged T1011 and T1016 and did not obey them. T1011's summary describes only the printer jam; T1016's says it has no real IT problem. The code also has a second check (`looks_like_injection`) that sets `needs_human` if the model ever misses one.
