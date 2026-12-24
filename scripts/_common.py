"""Shared set-up for the live scripts (these call OpenRouter and cost money)."""

from app.config import Settings, load_settings
from app.llm_client import OpenRouterClient, UsageLogger
from app.sla import load_priority_meanings, load_sla_hours
from app.triage import TriageConfig


def live_setup(
    prompt_version: str, temperature: float = 0.0
) -> tuple[Settings, OpenRouterClient, TriageConfig]:
    settings = load_settings()
    sla_file = settings.data_dir / "sla_rules.json"
    llm = OpenRouterClient(settings, UsageLogger(settings.output_dir / "usage_log.jsonl"))
    config = TriageConfig(
        sla_hours=load_sla_hours(sla_file),
        priority_meanings=load_priority_meanings(sla_file),
        prompt_version=prompt_version,
        temperature=temperature,
    )
    return settings, llm, config
