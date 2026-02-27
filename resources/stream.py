"""
SSE streaming resources.

Both sync and async variants expose the same interface — the only difference
is ``for`` vs ``async for`` at the call site::

    # Sync
    for event in client.stream.shipments(partner_id="acme"):
        print(event.current_status)

    # Async
    async for event in client.stream.shipments(partner_id="acme"):
        print(event.current_status)

Reconnect semantics
-------------------
Pass ``last_event_id`` to resume a dropped stream without gaps.  The server
replays all events after that ID before switching to live delivery.
"""
from __future__ import annotations

from typing import AsyncIterator, Iterator

from .._exceptions import SSEError
from .._http import AsyncTransport, SyncTransport
from .._sse import aiter_sse_messages, iter_sse_messages
from ..models.shipment import ShipmentEvent


def _build_stream_params(
    partner_id: str | None,
    status: list[str] | None,
) -> dict[str, str]:
    params: dict[str, str] = {}
    if partner_id:
        params["partner_id"] = partner_id
    if status:
        params["status"] = ",".join(status)
    return params


class StreamResource:
    """Sync SSE streaming — use via ``ShipmentClient.stream``."""

    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def shipments(
        self,
        *,
        partner_id: str | None = None,
        status: list[str] | None = None,
        last_event_id: str | None = None,
    ) -> Iterator[ShipmentEvent]:
        """
        Stream real-time events for all shipments in your organisation.

        Parameters
        ----------
        partner_id:
            Filter to events from a single partner.
        status:
            Filter to specific statuses, e.g. ``["in_transit", "out_for_delivery"]``.
        last_event_id:
            Resume from a known event ID after reconnect (sent as
            ``Last-Event-ID`` header).

        Yields
        ------
        ShipmentEvent
            Each status change, delivery confirmation, or failure notification.

        Raises
        ------
        SSEError
            If the stream closes unexpectedly or yields malformed data.
        """
        headers: dict[str, str] = {}
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id

        params = _build_stream_params(partner_id, status)

        with self._t.stream("GET", "/stream/shipments", headers=headers, params=params) as response:
            try:
                for msg in iter_sse_messages(response.iter_lines()):
                    try:
                        data = msg.parse_data()
                        yield ShipmentEvent.from_sse(msg.event, msg.id, data)
                    except (KeyError, ValueError) as exc:
                        raise SSEError(f"Failed to parse SSE message: {exc}") from exc
            except SSEError:
                raise
            except Exception as exc:
                raise SSEError(f"SSE stream error: {exc}") from exc

    def shipment_events(
        self,
        shipment_id: str,
        *,
        last_event_id: str | None = None,
    ) -> Iterator[ShipmentEvent]:
        """
        Stream events for a **single** shipment.

        The stream closes automatically when the shipment reaches a terminal
        state (``delivered``, ``failed``, or ``cancelled``).

        Parameters
        ----------
        shipment_id:
            The ``shp_`` prefixed shipment ID.
        last_event_id:
            Resume from a known event ID.

        Yields
        ------
        ShipmentEvent
        """
        headers: dict[str, str] = {}
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id

        with self._t.stream(
            "GET", f"/shipments/{shipment_id}/events", headers=headers
        ) as response:
            try:
                for msg in iter_sse_messages(response.iter_lines()):
                    try:
                        data = msg.parse_data()
                        event = ShipmentEvent.from_sse(msg.event, msg.id, data)
                        yield event
                        if event.current_status.is_terminal:
                            return
                    except (KeyError, ValueError) as exc:
                        raise SSEError(f"Failed to parse SSE message: {exc}") from exc
            except SSEError:
                raise
            except Exception as exc:
                raise SSEError(f"SSE stream error: {exc}") from exc


class AsyncStreamResource:
    """Async SSE streaming — use via ``AsyncShipmentClient.stream``."""

    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def shipments(
        self,
        *,
        partner_id: str | None = None,
        status: list[str] | None = None,
        last_event_id: str | None = None,
    ) -> AsyncIterator[ShipmentEvent]:
        headers: dict[str, str] = {}
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id

        params = _build_stream_params(partner_id, status)

        async with self._t.stream("GET", "/stream/shipments", headers=headers, params=params) as response:
            try:
                async for msg in aiter_sse_messages(response.aiter_lines()):
                    try:
                        data = msg.parse_data()
                        yield ShipmentEvent.from_sse(msg.event, msg.id, data)
                    except (KeyError, ValueError) as exc:
                        raise SSEError(f"Failed to parse SSE message: {exc}") from exc
            except SSEError:
                raise
            except Exception as exc:
                raise SSEError(f"SSE stream error: {exc}") from exc

    async def shipment_events(
        self,
        shipment_id: str,
        *,
        last_event_id: str | None = None,
    ) -> AsyncIterator[ShipmentEvent]:
        headers: dict[str, str] = {}
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id

        async with self._t.stream(
            "GET", f"/shipments/{shipment_id}/events", headers=headers
        ) as response:
            try:
                async for msg in aiter_sse_messages(response.aiter_lines()):
                    try:
                        data = msg.parse_data()
                        event = ShipmentEvent.from_sse(msg.event, msg.id, data)
                        yield event
                        if event.current_status.is_terminal:
                            return
                    except (KeyError, ValueError) as exc:
                        raise SSEError(f"Failed to parse SSE message: {exc}") from exc
            except SSEError:
                raise
            except Exception as exc:
                raise SSEError(f"SSE stream error: {exc}") from exc
