"""Tracing support: Future AGI traceAI (when installed/configured) + local JSONL span log."""

from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from keeper.config import get_settings

_FUTURE_AGI_INITIALIZED = False


def init_future_agi_tracing() -> bool:
    """Optionally register Future AGI traceAI OpenAI instrumentor.

    Safe no-op when packages or credentials are not present.
    """
    global _FUTURE_AGI_INITIALIZED
    if _FUTURE_AGI_INITIALIZED:
        return True
    settings = get_settings()
    if not (settings.fi_api_key and settings.fi_secret_key):
        return False
    try:
        from fi_instrumentation import register
        from fi_instrumentation.fi_types import ProjectType
        from traceai_openai import OpenAIInstrumentor

        provider = register(
            project_name=settings.fi_project_name,
            project_type=ProjectType.OBSERVE,
        )
        OpenAIInstrumentor().instrument(tracer_provider=provider)
        _FUTURE_AGI_INITIALIZED = True
        return True
    except Exception:
        return False


def _write_span(record: dict[str, Any], traces_path: Optional[Path] = None) -> None:
    path = Path(traces_path) if traces_path else get_settings().traces_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")


@contextmanager
def trace_span(
    name: str,
    attributes: Optional[dict[str, Any]] = None,
    trace_id: Optional[str] = None,
    traces_path: Optional[Path] = None,
) -> Iterator[dict[str, Any]]:
    """Record a timed span locally (and emit safe attributes without secrets)."""
    t0 = time.perf_counter()
    tid = trace_id or uuid.uuid4().hex[:12]
    sid = uuid.uuid4().hex[:8]
    meta: dict[str, Any] = dict(attributes or {})
    status = "ok"
    error_msg: Optional[str] = None
    try:
        yield meta
    except Exception as exc:
        status = "error"
        error_msg = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "trace_id": tid,
            "span_id": sid,
            "name": name,
            "status": status,
            "duration_ms": duration_ms,
            "attributes": meta,
        }
        if error_msg:
            record["error"] = error_msg
        try:
            _write_span(record, traces_path=traces_path)
        except Exception:
            # Never crash core app flow because of trace logging failure
            pass


def load_recent_traces(limit: int = 40, traces_path: Optional[Path] = None) -> list[dict[str, Any]]:
    path = Path(traces_path) if traces_path else get_settings().traces_path
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[dict[str, Any]] = []
    for line in reversed(lines[-limit:]):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out
