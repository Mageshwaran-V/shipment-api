"""Batches resource — bulk shipment ingestion and status polling."""
from __future__ import annotations

import time
from typing import Callable

from .._http import AsyncTransport, SyncTransport
from ..models.batch import Batch
from ..models.shipment import CreateShipmentRequest


class BatchesResource:
    """Sync batches resource — use via ``ShipmentClient.batches``."""

    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def create(
        self,
        partner_id: str,
        shipments: list[CreateShipmentRequest],
    ) -> Batch:
        """
        Submit a list of shipments as a single asynchronous batch (JSON).

        The batch is processed asynchronously.  Poll :meth:`get` or
        subscribe to ``batch.completed`` / ``batch.completed_with_errors``
        webhook events for the final result.

        Parameters
        ----------
        partner_id:
            Partner identifier — must match the ``partner_id`` on each shipment.
        shipments:
            List of 1–10 000 shipment requests.

        Returns
        -------
        Batch
            Initial batch record in ``queued`` or ``processing`` status.

        Raises
        ------
        PayloadTooLargeError
            More than 10 000 records submitted.
        """
        body = {
            "partner_id": partner_id,
            "shipments": [s.to_dict() for s in shipments],
        }
        response = self._t.request("POST", "/shipments/bulk", json=body)
        return Batch.from_dict(response.json())

    def create_from_csv(
        self,
        partner_id: str,
        shipments: list[CreateShipmentRequest],
        filename: str = "shipments.csv",
    ) -> Batch:
        """
        Submit shipments as a CSV multipart upload (FTP migration path).

        Generates a CSV from *shipments* and uploads it via
        ``multipart/form-data``, exactly as FTP partners did with
        ``PARTNER_SHIPMENT_*.csv`` files — but with full error reporting.

        Parameters
        ----------
        partner_id:
            Partner identifier.
        shipments:
            List of shipment requests to serialise as CSV rows.
        filename:
            Name embedded in the multipart part (cosmetic only).
        """
        csv_bytes = CreateShipmentRequest.batch_to_csv(shipments)
        response = self._t.request(
            "POST",
            "/shipments/bulk",
            data={"partner_id": partner_id},
            files={"file": (filename, csv_bytes, "text/csv")},
        )
        return Batch.from_dict(response.json())

    def get(self, batch_id: str) -> Batch:
        """
        Retrieve the current status of a batch.

        When ``batch.has_failures`` is ``True``, ``batch.failures`` lists
        per-row errors so only failed rows need to be resubmitted.
        """
        response = self._t.request("GET", f"/batches/{batch_id}")
        return Batch.from_dict(response.json())

    def wait(
        self,
        batch_id: str,
        *,
        poll_interval: float = 2.0,
        timeout: float = 300.0,
        on_poll: Callable[[Batch], None] | None = None,
    ) -> Batch:
        """
        Block until the batch reaches a terminal state.

        Parameters
        ----------
        batch_id:
            Batch to poll.
        poll_interval:
            Seconds between polling requests (default 2 s).
        timeout:
            Maximum total wait time in seconds (default 5 min).
        on_poll:
            Optional callback invoked with each :class:`Batch` response,
            useful for progress reporting.

        Raises
        ------
        TimeoutError
            Batch did not complete within *timeout* seconds.
        """
        deadline = time.monotonic() + timeout
        while True:
            batch = self.get(batch_id)
            if on_poll:
                on_poll(batch)
            if batch.is_done:
                return batch
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Batch {batch_id!r} did not complete within {timeout}s"
                )
            time.sleep(min(poll_interval, remaining))


class AsyncBatchesResource:
    """Async batches resource — use via ``AsyncShipmentClient.batches``."""

    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def create(
        self,
        partner_id: str,
        shipments: list[CreateShipmentRequest],
    ) -> Batch:
        body = {
            "partner_id": partner_id,
            "shipments": [s.to_dict() for s in shipments],
        }
        response = await self._t.request("POST", "/shipments/bulk", json=body)
        return Batch.from_dict(response.json())

    async def create_from_csv(
        self,
        partner_id: str,
        shipments: list[CreateShipmentRequest],
        filename: str = "shipments.csv",
    ) -> Batch:
        csv_bytes = CreateShipmentRequest.batch_to_csv(shipments)
        response = await self._t.request(
            "POST",
            "/shipments/bulk",
            data={"partner_id": partner_id},
            files={"file": (filename, csv_bytes, "text/csv")},
        )
        return Batch.from_dict(response.json())

    async def get(self, batch_id: str) -> Batch:
        response = await self._t.request("GET", f"/batches/{batch_id}")
        return Batch.from_dict(response.json())

    async def wait(
        self,
        batch_id: str,
        *,
        poll_interval: float = 2.0,
        timeout: float = 300.0,
        on_poll: Callable[[Batch], None] | None = None,
    ) -> Batch:
        import asyncio

        deadline = time.monotonic() + timeout
        while True:
            batch = await self.get(batch_id)
            if on_poll:
                on_poll(batch)
            if batch.is_done:
                return batch
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Batch {batch_id!r} did not complete within {timeout}s"
                )
            await asyncio.sleep(min(poll_interval, remaining))
