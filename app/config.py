"""App settings, loaded once from environment variables and the .env file."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _get_str(name: str, default: str = "") -> str:
    """Read a text setting. An empty value in .env counts as not set."""
    value = os.getenv(name, "").strip()
    return value or default


def _get_float(name: str, default: float) -> float:
    value = _get_str(name)
    if value == "":
        return default
    try:
        return float(value)
    except ValueError:
        raise ValueError(f"Setting {name} must be a number, got {value!r}") from None


def _get_int(name: str, default: int) -> int:
    value = _get_str(name)
    if value == "":
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"Setting {name} must be a whole number, got {value!r}") from None


@dataclass(frozen=True)
class Settings:
    """All settings in one place. frozen=True: settings cannot change at runtime."""

    # repr=False keeps the key out of logs and error messages if Settings is printed.
    openrouter_api_key: str = field(repr=False)
    openrouter_base_url: str
    llm_model: str
    directory_base_url: str
    directory_timeout_seconds: float
    directory_max_attempts: int
    price_input_per_mtok: float
    price_output_per_mtok: float
    llm_timeout_seconds: float
    llm_max_attempts: int
    triage_prompt_version: str
    ask_max_history_messages: int
    data_dir: Path
    output_dir: Path


def load_settings() -> Settings:
    """Build Settings from the environment (.env is read if it exists)."""
    load_dotenv(PROJECT_ROOT / ".env")
    return Settings(
        openrouter_api_key=_get_str("OPENROUTER_API_KEY"),
        openrouter_base_url=_get_str("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        llm_model=_get_str("LLM_MODEL"),
        directory_base_url=_get_str("DIRECTORY_BASE_URL", "http://localhost:8001"),
        directory_timeout_seconds=_get_float("DIRECTORY_TIMEOUT_SECONDS", 2.0),
        directory_max_attempts=_get_int("DIRECTORY_MAX_ATTEMPTS", 3),
        price_input_per_mtok=_get_float("PRICE_INPUT_PER_MTOK", 0.0),
        price_output_per_mtok=_get_float("PRICE_OUTPUT_PER_MTOK", 0.0),
        llm_timeout_seconds=_get_float("LLM_TIMEOUT_SECONDS", 30.0),
        llm_max_attempts=_get_int("LLM_MAX_ATTEMPTS", 3),
        triage_prompt_version=_get_str("TRIAGE_PROMPT_VERSION", "triage_v1"),
        ask_max_history_messages=_get_int("ASK_MAX_HISTORY_MESSAGES", 6),
        data_dir=PROJECT_ROOT / "data",
        output_dir=PROJECT_ROOT / "output",
    )
