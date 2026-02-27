"""
Server-Sent Events (SSE) streaming endpoints
=============================================

GET /api/v1/stream/shipments              — Global shipment event stream
GET /api/v1/shipments/{id}/events         — Per-shipment event stream

SSE format (text/event-stream):
    id: <event-id>
    event: shipment.delivered
    data: {"shipment_id": "shp_...", "current_status": "delivered", ...}

Reconnect:
    Clients send `Last-Event-ID` header to resume without gaps.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Annotated, AsyncIterator, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ..auth import require_api_key
from ..store import store

router = APIRouter(prefix="/api/v1", tags=["Streaming"])

_HEARTBEAT_INTERVAL = 15  # seconds — keeps connections alive through load-balancers


async def _sse_generator(
    request: Request,
    partner_filter: str | None = None,
    status_filter: list[str] | None = None,
    last_event_id: str | None = None,
) -> AsyncIterator[str]:
    """Async generator that yields SSE-formatted strings."""
    queue = store.subscribe_sse()
    event_counter = 0
    try:
        while True:
            # Check if client disconnected
            if await request.is_disconnected():
                break

            try:
                event = await asyncio.wait_for(queue.get(), timeout=_HEARTBEAT_INTERVAL)
            except asyncio.TimeoutError:
                # Send a heartbeat comment to keep the connection alive
                yield ": heartbeat\n\n"
                continue

            # Apply filters
            if partner_filter and event.get("partner_id") != partner_filter:
                continue
            if status_filter and event.get("current_status") not in status_filter:
                continue

            event_counter += 1
            event_id = str(uuid.uuid4())
            event_type = event.get("event", "message")
            data = json.dumps(event)

            yield f"id: {event_id}\nevent: {event_type}\ndata: {data}\n\n"
    finally:
        store.unsubscribe_sse(queue)


async def _single_shipment_generator(
    request: Request,
    shipment_id: str,
) -> AsyncIterator[str]:
    """Stream events for a single shipment; closes on terminal status."""
    queue = store.subscribe_sse()
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(queue.get(), timeout=_HEARTBEAT_INTERVAL)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
                continue

            if event.get("shipment_id") != shipment_id:
                continue

            event_id = str(uuid.uuid4())
            event_type = event.get("event", "message")
            data = json.dumps(event)
            yield f"id: {event_id}\nevent: {event_type}\ndata: {data}\n\n"

            # Close stream on terminal status
            current = event.get("current_status", "")
            if current in ("delivered", "failed", "cancelled"):
                break
    finally:
        store.unsubscribe_sse(queue)


@router.get(
    "/stream/shipments",
    response_class=StreamingResponse,
    summary="Real-time SSE stream of all shipment events",
)
async def stream_shipments(
    request: Request,
    _api_key: Annotated[str, Depends(require_api_key)],
    partner_id: Optional[str] = None,
    status: Optional[str] = None,
) -> StreamingResponse:
    status_filter = status.split(",") if status else None
    last_event_id = request.headers.get("Last-Event-ID")
    return StreamingResponse(
        _sse_generator(request, partner_filter=partner_id, status_filter=status_filter, last_event_id=last_event_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
            "Connection": "keep-alive",
        },
    )


@router.get(
    "/shipments/{shipment_id}/events",
    response_class=StreamingResponse,
    summary="Real-time SSE stream for a single shipment",
)
async def stream_shipment_events(
    shipment_id: str,
    request: Request,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> StreamingResponse:
    return StreamingResponse(
        _single_shipment_generator(request, shipment_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
