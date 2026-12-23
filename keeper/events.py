"""In-process async event broker for real-time Server-Sent Events (SSE)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any, AsyncIterator

_lock = threading.Lock()
_subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = set()


def publish(event_type: str, payload: dict[str, Any] | None = None) -> None:
    """Thread-safe broadcast to all connected SSE browser clients."""
    msg = json.dumps(
        {"type": event_type, "ts": round(time.time(), 3), "data": payload or {}},
        default=str,
    )
    frame = f"event: {event_type}\ndata: {msg}\n\n"
    with _lock:
        targets = list(_subscribers)
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(_safe_put, queue, frame)
        except RuntimeError:
            pass


def _safe_put(queue: asyncio.Queue[str], item: str) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        queue.put_nowait(item)
    except asyncio.QueueFull:
        pass


async def subscribe() -> AsyncIterator[str]:
    """Yield SSE frames with keep-alive heartbeats."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    entry = (loop, queue)
    with _lock:
        _subscribers.add(entry)
    try:
        yield f"event: connected\ndata: {json.dumps({'status': 'live'})}\n\n"
        while True:
            try:
                frame = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield frame
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        with _lock:
            _subscribers.discard(entry)
