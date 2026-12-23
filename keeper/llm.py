"""OpenAI-compatible LLM client (Gemini Flash by default) with timeout, retries, and tracing."""

from __future__ import annotations

import json
import re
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


def call_json_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    trace_name: str = "llm.json_call",
    trace_id: Optional[str] = None,
    timeout: Optional[float] = None,
    max_retries: Optional[int] = None,
) -> dict[str, Any]:
    """Call the configured OpenAI-compatible model and parse JSON output.

    Never logs API keys. Raises LLMError("MODEL_TIMEOUT", ...) or LLMError("INVALID_OUTPUT", ...).
    """
    settings = get_settings()
    if not settings.has_llm_key:
        raise LLMError("MODEL_TIMEOUT", "No LLM_API_KEY configured in environment.")

    # Call Future AGI tracing setup BEFORE creating OpenAI client
    init_future_agi_tracing()

    from openai import APITimeoutError, OpenAI

    client = OpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout=timeout if timeout is not None else settings.llm_timeout_seconds,
        max_retries=max_retries if max_retries is not None else settings.llm_max_retries,
    )

    with trace_span(
        trace_name,
        attributes={
            "model": settings.llm_model,
            "temperature": settings.llm_temperature,
            "base_url": settings.llm_base_url,
        },
        trace_id=trace_id,
    ) as meta:
        try:
            response = client.chat.completions.create(
                model=settings.llm_model,
                temperature=settings.llm_temperature,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
        except APITimeoutError as exc:
            meta["error_code"] = "MODEL_TIMEOUT"
            raise LLMError("MODEL_TIMEOUT", f"Model timed out: {exc}") from exc
        except Exception as exc:
            meta["error_code"] = "MODEL_TIMEOUT"
            raise LLMError("MODEL_TIMEOUT", f"Model call failed: {type(exc).__name__}: {exc}") from exc

        content = (response.choices[0].message.content or "").strip() if response.choices else ""
        usage = getattr(response, "usage", None)
        if usage is not None:
            meta["prompt_tokens"] = getattr(usage, "prompt_tokens", None)
            meta["completion_tokens"] = getattr(usage, "completion_tokens", None)
        cleaned = _strip_json_fences(content)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            meta["error_code"] = "INVALID_OUTPUT"
            raise LLMError("INVALID_OUTPUT", f"Malformed JSON from model: {exc}") from exc
        if not isinstance(parsed, dict):
            meta["error_code"] = "INVALID_OUTPUT"
            raise LLMError("INVALID_OUTPUT", "Model JSON output was not an object.")
        return parsed
