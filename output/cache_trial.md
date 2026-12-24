# Prompt caching trial

Model: `anthropic/claude-haiku-5.5` via OpenRouter. The system prompt is sent with `cache_control: {"type": "ephemeral"}`. Same question sent twice in a row.

| Trial | Call | input tokens | cache_write_tokens | cached_tokens (read) |
|---|---|---|---|---|
| A_real_prompt | 1 | 1605 | 0 | 1589 |
| A_real_prompt | 2 | 1605 | 0 | 1589 |
| B_padded_x6 | 1 | 9540 | 9524 | 0 |
| B_padded_x6 | 2 | 9540 | 0 | 9524 |
