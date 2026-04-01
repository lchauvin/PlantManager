"""Configuration — loads settings from .env file or environment variables."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_VALID_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}


@dataclass
class Settings:
    # LLM provider
    llm_provider: str = "anthropic"          # anthropic | openai | ollama
    llm_model: str = ""                       # leave blank to use provider default
    llm_api_key: str = ""
    ollama_host: str = "http://localhost:11434"

    # MQTT
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883

    # Storage
    db_path: Path = field(default_factory=lambda: Path("data/plant_monitor.db"))
    plant_profiles_path: Path = field(default_factory=lambda: Path("data/plant_profiles.json"))

    # Notifications (Slack Incoming Webhook)
    slack_webhook_url: str = ""

    # Logging
    log_level: str = "INFO"

    # Scheduler
    daily_digest_hour: int = 8

    # Alert cooldown per plant (minutes)
    alert_cooldown_minutes: int = 60


def _parse_int(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer, got: {raw!r}") from exc

    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got: {value}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got: {value}")
    return value


def _resolve_path(raw_path: str, default: str) -> Path:
    path = Path(raw_path or default)
    if path.is_absolute():
        return path
    return (_PROJECT_ROOT / path).resolve()


def load_settings() -> Settings:
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    if provider not in ("anthropic", "openai", "ollama"):
        raise ValueError(f"LLM_PROVIDER must be anthropic, openai, or ollama — got: {provider!r}")
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    if log_level not in _VALID_LOG_LEVELS:
        raise ValueError(
            f"LOG_LEVEL must be one of {sorted(_VALID_LOG_LEVELS)}, got: {log_level!r}"
        )

    return Settings(
        llm_provider=provider,
        llm_model=os.getenv("LLM_MODEL", ""),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        ollama_host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        mqtt_host=os.getenv("MQTT_HOST", "localhost"),
        mqtt_port=_parse_int("MQTT_PORT", 1883, minimum=1, maximum=65535),
        db_path=_resolve_path(os.getenv("DB_PATH", "data/plant_monitor.db"), "data/plant_monitor.db"),
        plant_profiles_path=_resolve_path(
            os.getenv("PLANT_PROFILES_PATH", "data/plant_profiles.json"),
            "data/plant_profiles.json",
        ),
        slack_webhook_url=os.getenv("SLACK_WEBHOOK_URL", ""),
        log_level=log_level,
        daily_digest_hour=_parse_int("DAILY_DIGEST_HOUR", 8, minimum=0, maximum=23),
        alert_cooldown_minutes=_parse_int("ALERT_COOLDOWN_MINUTES", 60, minimum=1),
    )


settings = load_settings()
