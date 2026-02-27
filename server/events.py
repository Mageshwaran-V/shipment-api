"""
Webhook delivery and SSE event publishing.

In production replace fire-and-forget asyncio tasks with a proper
job queue (Celery, ARQ, Dramatiq, etc.) for durability and retries.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from .store import store

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sign(payload: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def _deliver_webhook(wh: dict[str, Any], event_data: dict[str, Any]) -> None:
    """Attempt to POST a webhook payload to the registered URL (best-effort)."""
    payload = json.dumps(event_data).encode()
    secret = wh.get("secret", "")
    headers = {
        "Content-Type": "application/json",
        "X-Shipment-Signature": _sign(payload, secret) if secret else "",
        "X-Webhook-Event": event_data.get("event", ""),
    }
    url = wh["url"]
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, content=payload, headers=headers)
            if resp.is_success:
                logger.debug("Webhook %s delivered to %s", wh["id"], url)
                return
            logger.warning(
                "Webhook %s → %s returned %s (attempt %d)",
                wh["id"], url, resp.status_code, attempt + 1,
            )
        except Exception as exc:
            logger.warning("Webhook %s delivery error (attempt %d): %s", wh["id"], attempt + 1, exc)
        await asyncio.sleep(2 ** attempt)  # 1s, 2s, 4s


async def publish_event(event_type: str, payload: dict[str, Any]) -> None:
    """Fan-out an event to all SSE subscribers and matching webhook endpoints."""
    sse_msg: dict[str, Any] = {
        "event": event_type,
        **payload,
        "occurred_at": _now_iso(),
    }

    # SSE broadcast
    await store.publish_sse(sse_msg)

    # Webhook delivery (fire-and-forget tasks)
    webhooks = store.all_webhooks_for_event(event_type)
    for wh in webhooks:
        asyncio.create_task(_deliver_webhook(wh, sse_msg))
