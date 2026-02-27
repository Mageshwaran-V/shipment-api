"""
In-memory store for shipments, batches, and webhooks.

In production replace with a real database (PostgreSQL + SQLAlchemy,
MongoDB, DynamoDB, etc.).  The interface is identical — just swap
``MemoryStore`` for a DB-backed implementation.
"""
from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone
from typing import Any, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    """Thread-safe in-memory store.  Safe for asyncio + background threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # keyed by id
        self._shipments: dict[str, dict[str, Any]] = {}
        self._batches: dict[str, dict[str, Any]] = {}
        # keyed by partner_id -> list of webhooks
        self._webhooks: dict[str, list[dict[str, Any]]] = {}
        # idempotency: key -> shipment_id
        self._idempotency: dict[str, str] = {}
        # SSE subscribers: list of asyncio.Queue
        self._sse_queues: list[asyncio.Queue] = []

    # ── Shipments ──────────────────────────────────────────────────────────────

    def get_shipment(self, shipment_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._shipments.get(shipment_id)

    def save_shipment(self, shipment: dict[str, Any]) -> None:
        with self._lock:
            self._shipments[shipment["id"]] = shipment

    def check_idempotency(self, key: str) -> Optional[str]:
        """Return existing shipment_id if key was already used, else None."""
        with self._lock:
            return self._idempotency.get(key)

    def set_idempotency(self, key: str, shipment_id: str) -> None:
        with self._lock:
            self._idempotency[key] = shipment_id

    def check_duplicate_tracking(self, partner_id: str, tracking_number: str) -> bool:
        with self._lock:
            for s in self._shipments.values():
                if s["partner_id"] == partner_id and s["tracking_number"] == tracking_number:
                    return True
        return False

    def update_shipment_status(
        self,
        shipment_id: str,
        status: str,
        location: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            ship = self._shipments.get(shipment_id)
            if ship is None:
                return None
            old_status = ship["status"]
            now = _now()
            ship["status"] = status
            ship["updated_at"] = now
            ship["timeline"].append({
                "status": status,
                "at": now,
                "location": location,
                "note": note,
            })
            return {**ship, "_old_status": old_status}

    # ── Batches ────────────────────────────────────────────────────────────────

    def get_batch(self, batch_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._batches.get(batch_id)

    def save_batch(self, batch: dict[str, Any]) -> None:
        with self._lock:
            self._batches[batch["batch_id"]] = batch

    def update_batch(self, batch_id: str, updates: dict[str, Any]) -> None:
        with self._lock:
            if batch_id in self._batches:
                self._batches[batch_id].update(updates)

    # ── Webhooks ───────────────────────────────────────────────────────────────

    def list_webhooks(self, partner_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._webhooks.get(partner_id, []))

    def get_webhook(self, partner_id: str, webhook_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            for wh in self._webhooks.get(partner_id, []):
                if wh["id"] == webhook_id:
                    return wh
        return None

    def save_webhook(self, partner_id: str, webhook: dict[str, Any]) -> None:
        with self._lock:
            self._webhooks.setdefault(partner_id, []).append(webhook)

    def update_webhook(
        self, partner_id: str, webhook_id: str, updates: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        with self._lock:
            for wh in self._webhooks.get(partner_id, []):
                if wh["id"] == webhook_id:
                    wh.update(updates)
                    return wh
        return None

    def delete_webhook(self, partner_id: str, webhook_id: str) -> bool:
        with self._lock:
            webhooks = self._webhooks.get(partner_id, [])
            before = len(webhooks)
            self._webhooks[partner_id] = [w for w in webhooks if w["id"] != webhook_id]
            return len(self._webhooks[partner_id]) < before

    def all_webhooks_for_event(self, event: str) -> list[dict[str, Any]]:
        """Return all webhook registrations that subscribe to *event*."""
        with self._lock:
            result = []
            for webhooks in self._webhooks.values():
                for wh in webhooks:
                    if event in wh.get("events", []):
                        result.append(wh)
            return result

    # ── SSE fan-out ────────────────────────────────────────────────────────────

    def subscribe_sse(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        with self._lock:
            self._sse_queues.append(q)
        return q

    def unsubscribe_sse(self, q: asyncio.Queue) -> None:
        with self._lock:
            try:
                self._sse_queues.remove(q)
            except ValueError:
                pass

    async def publish_sse(self, event: dict[str, Any]) -> None:
        with self._lock:
            queues = list(self._sse_queues)
        for q in queues:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # slow consumer — drop event rather than block


# Singleton store shared across all routers
store = MemoryStore()
