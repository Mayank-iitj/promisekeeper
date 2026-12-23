"""OpenAI-compatible LLM client with automatic rate-limit failover, retries, and tracing."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Optional

from keeper.config import get_settings
from keeper.trace import init_future_agi_tracing, trace_span


class LLMError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return text


def _candidate_models(primary: str, fallbacks: tuple[str, ...]) -> list[str]:
    ordered: list[str] = []
    for m in (primary, *fallbacks):
        name = (m or "").strip()
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def call_json_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    trace_name: str = "llm.json_call",
    trace_id: Optional[str] = None,
    timeout: Optional[float] = None,
    max_retries: Optional[int] = None,
) -> dict[str, Any]:
    """Call configured model with automatic failover across fallback models on 429/503/timeout.

    Never logs API keys. Raises LLMError("RATE_LIMITED" | "MODEL_TIMEOUT" | "INVALID_OUTPUT", ...).
    """
    settings = get_settings()
    if not settings.has_llm_key:
        raise LLMError("MODEL_TIMEOUT", "No LLM_API_KEY configured in environment.")

    # Call Future AGI tracing setup BEFORE creating OpenAI client
    init_future_agi_tracing()

    from openai import APITimeoutError, InternalServerError, OpenAI, RateLimitError

    client = OpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout=timeout if timeout is not None else settings.llm_timeout_seconds,
        max_retries=0,  # Handle retries & failover explicitly below for full trace visibility
    )

    models = _candidate_models(settings.llm_model, settings.llm_fallback_models)
    attempts_per_model = max(1, (max_retries if max_retries is not None else settings.llm_max_retries))
    last_error_code = "MODEL_TIMEOUT"
    last_error_msg = "All configured models failed."
    attempted: list[str] = []

    with trace_span(
        trace_name,
        attributes={
            "primary_model": settings.llm_model,
            "temperature": settings.llm_temperature,
            "base_url": settings.llm_base_url,
        },
        trace_id=trace_id,
    ) as meta:
        for model_name in models:
            for attempt in range(attempts_per_model):
                attempted.append(f"{model_name}#{attempt + 1}")
                try:
                    response = client.chat.completions.create(
                        model=model_name,
                        temperature=settings.llm_temperature,
                        response_format={"type": "json_object"},
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    )
                    content = (response.choices[0].message.content or "").strip() if response.choices else ""
                    usage = getattr(response, "usage", None)
                    meta["model"] = model_name
                    meta["failover_used"] = model_name != settings.llm_model
                    meta["attempts"] = attempted
                    if usage is not None:
                        meta["prompt_tokens"] = getattr(usage, "prompt_tokens", None)
                        meta["completion_tokens"] = getattr(usage, "completion_tokens", None)

                    cleaned = _strip_json_fences(content)
                    try:
                        parsed = json.loads(cleaned)
                    except json.JSONDecodeError as exc:
                        meta["error_code"] = "INVALID_OUTPUT"
                        raise LLMError("INVALID_OUTPUT", f"Malformed JSON from {model_name}: {exc}") from exc
                    if not isinstance(parsed, dict):
                        meta["error_code"] = "INVALID_OUTPUT"
                        raise LLMError("INVALID_OUTPUT", f"Model {model_name} JSON output was not an object.")
                    return parsed
                except RateLimitError as exc:
                    last_error_code = "RATE_LIMITED"
                    last_error_msg = f"Rate limited (429) on {model_name}: {exc}"
                    if attempt + 1 < attempts_per_model:
                        time.sleep(0.8 * (attempt + 1))
                        continue
                    break  # Fail over to next model immediately
                except (APITimeoutError, InternalServerError) as exc:
                    last_error_code = "MODEL_TIMEOUT"
                    last_error_msg = f"{type(exc).__name__} on {model_name}: {exc}"
                    if attempt + 1 < attempts_per_model:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    break
                except LLMError:
                    raise
                except Exception as exc:
                    last_error_code = "MODEL_TIMEOUT"
                    last_error_msg = f"Model call failed on {model_name}: {type(exc).__name__}: {exc}"
                    break

        meta["attempts"] = attempted
        meta["error_code"] = last_error_code
        raise LLMError(last_error_code, last_error_msg)
