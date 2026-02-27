"""Shipments resource — submit and retrieve individual shipments."""
from __future__ import annotations

import uuid
from typing import Any

from .._http import AsyncTransport, SyncTransport
from ..models.shipment import CreateShipmentRequest, Shipment


class ShipmentsResource:
    """Sync shipments resource — use via ``ShipmentClient.shipments``."""

    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def create(
        self,
        request: CreateShipmentRequest,
        *,
        idempotency_key: str | None = None,
    ) -> Shipment:
        """
        Submit a single shipment.

        Parameters
        ----------
        request:
            The shipment to submit.
        idempotency_key:
            Caller-supplied key (stable string, max 255 chars).  Repeating the
            same key within 24 h returns the original response without creating
            a duplicate.  A UUID v4 is generated automatically when omitted.

        Returns
        -------
        Shipment
            The newly created shipment in ``received`` status.

        Raises
        ------
        ConflictError
            Duplicate tracking number and no idempotency key.
        ValidationError
            Body failed schema or business-rule validation.
        """
        headers = {
            "Idempotency-Key": idempotency_key or str(uuid.uuid4()),
        }
        response = self._t.request(
            "POST",
            "/shipments",
            headers=headers,
            json=request.to_dict(),
        )
        return Shipment.from_dict(response.json())

    def get(self, shipment_id: str) -> Shipment:
        """
        Retrieve a shipment by ID, including its full status timeline.

        Parameters
        ----------
        shipment_id:
            The ``shp_`` prefixed ID returned at creation.

        Raises
        ------
        NotFoundError
            No shipment with that ID exists for your organisation.
        """
        response = self._t.request("GET", f"/shipments/{shipment_id}")
        return Shipment.from_dict(response.json())

    def cancel(self, shipment_id: str) -> None:
        """
        Cancel a shipment that has not yet reached ``in_transit`` status.

        Raises
        ------
        ConflictError
            Shipment is already in transit or in a terminal state.
        NotFoundError
            No shipment with that ID exists.
        """
        self._t.request(
            "DELETE",
            f"/shipments/{shipment_id}",
            retryable=False,
        )


class AsyncShipmentsResource:
    """Async shipments resource — use via ``AsyncShipmentClient.shipments``."""

    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def create(
        self,
        request: CreateShipmentRequest,
        *,
        idempotency_key: str | None = None,
    ) -> Shipment:
        headers = {
            "Idempotency-Key": idempotency_key or str(uuid.uuid4()),
        }
        response = await self._t.request(
            "POST",
            "/shipments",
            headers=headers,
            json=request.to_dict(),
        )
        return Shipment.from_dict(response.json())

    async def get(self, shipment_id: str) -> Shipment:
        response = await self._t.request("GET", f"/shipments/{shipment_id}")
        return Shipment.from_dict(response.json())

    async def cancel(self, shipment_id: str) -> None:
        await self._t.request(
            "DELETE",
            f"/shipments/{shipment_id}",
            retryable=False,
        )
