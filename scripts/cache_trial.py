"""Prompt caching trial on the policy text (LIVE, costs a little).

    python -m scripts.cache_trial

Sends the same question twice and records what the usage fields show.
Trial A uses the real /ask prompt. Trial B repeats the policy text several times
(only in this experiment) to see whether a prompt above the provider's minimum
cacheable size is cached. Writes output/cache_trial.md.
"""

import asyncio

from app.ask import AskConfig, build_messages, load_ask_prompt
from app.config import load_settings
from app.llm_client import LLMReply, OpenRouterClient, UsageLogger

QUESTION = "How often do I have to change my password?"
PADDING_COPIES = 6


async def run_twice(llm: OpenRouterClient, system_prompt: str, label: str) -> list[LLMReply]:
    config = AskConfig(system_prompt=system_prompt)
    replies = []
    for _ in range(2):
        messages, estimate = build_messages(QUESTION, [], config)
        replies.append(
            await llm.chat(
                messages,
                prompt_version=f"ask_v1_cache_trial_{label}",
                purpose="cache_trial",
                max_tokens=150,
                estimated_input_tokens=estimate,
            )
        )
    return replies


async def main() -> None:
    settings = load_settings()
    llm = OpenRouterClient(settings, UsageLogger(settings.output_dir / "usage_log.jsonl"))
    prompt = load_ask_prompt(settings.data_dir / "it_policy.txt")
    padded = prompt + "\n\n" + "\n\n".join([prompt] * (PADDING_COPIES - 1))

    lines = [
        "# Prompt caching trial",
        "",
        f"Model: `{settings.llm_model}` via OpenRouter. The system prompt is sent with "
        '`cache_control: {"type": "ephemeral"}`. Same question sent twice in a row.',
        "",
        "| Trial | Call | input tokens | cache_write_tokens | cached_tokens (read) |",
        "|---|---|---|---|---|",
    ]
    for label, system_prompt in (("A_real_prompt", prompt), ("B_padded_x6", padded)):
        for i, r in enumerate(await run_twice(llm, system_prompt, label), 1):
            lines.append(
                f"| {label} | {i} | {r.input_tokens} | {r.cache_write_tokens} | {r.cached_tokens} |"
            )
            print(label, i, r.input_tokens, r.cache_write_tokens, r.cached_tokens)
    (settings.output_dir / "cache_trial.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
