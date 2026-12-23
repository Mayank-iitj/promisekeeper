"""Configuration loaded from environment (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

# Default simulated clock start for demo mode
DEFAULT_SIMULATED_NOW = datetime(2026, 12, 23, 10, 0, 0, tzinfo=IST)


@dataclass(frozen=True)
class Settings:
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_fallback_models: tuple[str, ...]
    mode: str  # "auto", "live", "demo"
    db_path: Path
    traces_path: Path
    fi_api_key: str
    fi_secret_key: str
    fi_project_name: str
    clock_mode: str = "realtime"  # "realtime" (production 24x7) or "simulated"
    auto_seed: bool = False  # Never inject fake/mock data automatically in production
    check_interval_seconds: int = 60
    enable_worker: bool = True
    ingest_api_key: str = ""
    alert_webhook_url: str = ""
    host: str = "0.0.0.0"
    port: int = 8000
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    llm_temperature: float = 0.0

    @property
    def has_llm_key(self) -> bool:
        return bool(self.llm_api_key.strip())

    @property
    def effective_mode(self) -> str:
        m = self.mode.lower().strip()
        if m == "live":
            return "live"
        if m == "demo":
            return "demo"
        return "live" if self.has_llm_key else "demo"

    @property
    def is_realtime_clock(self) -> bool:
        return self.clock_mode.lower().strip() == "realtime"


def _resolve_path(raw: str, default_rel: str) -> Path:
    p = Path(raw or default_rel)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p


def _parse_bool(raw: str, default: bool = True) -> bool:
    if not raw:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_int(raw: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(raw))
    except (TypeError, ValueError):
        return default


def _parse_models(raw: str) -> tuple[str, ...]:
    items = [m.strip() for m in (raw or "").split(",") if m.strip()]
    return tuple(items)


def get_settings() -> Settings:
    return Settings(
        llm_api_key=os.getenv("LLM_API_KEY", os.getenv("GEMINI_API_KEY", os.getenv("OPENAI_API_KEY", ""))),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"),
        llm_model=os.getenv("LLM_MODEL", "gemini-3.1-flash-lite"),
        llm_fallback_models=_parse_models(
            os.getenv(
                "LLM_FALLBACK_MODELS",
                "gemini-3.1-flash-lite-preview,gemini-flash-lite-latest,gemini-3-flash-preview",
            )
        ),
        mode=os.getenv("PROMISE_KEEPER_MODE", "auto"),
        db_path=_resolve_path(os.getenv("PROMISE_KEEPER_DB", ""), "data/promise_keeper.db"),
        traces_path=_resolve_path(os.getenv("PROMISE_KEEPER_TRACES", ""), "artifacts/traces.jsonl"),
        fi_api_key=os.getenv("FI_API_KEY", ""),
        fi_secret_key=os.getenv("FI_SECRET_KEY", ""),
        fi_project_name=os.getenv("FI_PROJECT_NAME", "promise-keeper"),
        clock_mode=os.getenv("CLOCK_MODE", "realtime"),
        auto_seed=_parse_bool(os.getenv("AUTO_SEED", "false"), default=False),
        check_interval_seconds=_parse_int(os.getenv("CHECK_INTERVAL_SECONDS", "60"), 60, minimum=5),
        enable_worker=_parse_bool(os.getenv("ENABLE_WORKER", "true"), default=True),
        ingest_api_key=os.getenv("INGEST_API_KEY", "").strip(),
        alert_webhook_url=os.getenv("ALERT_WEBHOOK_URL", "").strip(),
        host=os.getenv("HOST", "0.0.0.0").strip() or "0.0.0.0",
        port=_parse_int(os.getenv("PORT", "8000"), 8000, minimum=1),
    )
