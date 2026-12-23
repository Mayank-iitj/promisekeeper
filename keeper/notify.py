"""Optional outbound webhook alerts for human support leads (never contacts customers)."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any, Optional

from keeper.config import get_settings

logger = logging.getLogger("promisekeeper.notify")


def send_lead_alert(
    event: str,
    payload: dict[str, Any],
    *,
    webhook_url: Optional[str] = None,
    timeout: float = 10.0,
    max_retries: int = 2,
) -> bool:
    """POST a signed-free JSON alert to the configured internal lead webhook (Slack/Discord/ops).

    Fails safe (never raises into worker/request loops and never logs full webhook URL secrets).
    """
    url = (webhook_url if webhook_url is not None else get_settings().alert_webhook_url).strip()
    if not url:
        return False

    body = json.dumps({"event": event, "source": "promise-keeper", "data": payload}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "PromiseKeeper/1.0"},
        method="POST",
    )

    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= resp.status < 300:
                    return True
                logger.warning("Alert webhook returned HTTP %s (attempt %d)", resp.status, attempt + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning("Alert webhook error on attempt %d: %s", attempt + 1, type(exc).__name__)
        if attempt < max_retries:
            time.sleep(0.5 * (attempt + 1))

    return False
