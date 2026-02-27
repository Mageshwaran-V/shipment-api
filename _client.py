"""
Sync and async top-level client classes.

Sync usage::

    with ShipmentClient(api_key="...") as client:
        shipment = client.shipments.create(request)

Async usage::

    async with AsyncShipmentClient(api_key="...") as client:
        shipment = await client.shipments.create(request)
"""
from __future__ import annotations

from typing import Any

import httpx

from ._http import (
    AsyncTransport,
    SyncTransport,
    _DEFAULT_BASE_URL,
    _DEFAULT_MAX_RETRIES,
    _DEFAULT_TIMEOUT,
)
from .resources.batches import AsyncBatchesResource, BatchesResource
from .resources.shipments import AsyncShipmentsResource, ShipmentsResource
from .resources.stream import AsyncStreamResource, StreamResource
from .resources.webhooks import AsyncWebhooksResource, WebhooksResource


class ShipmentClient:
    """
    Synchronous Shipment API client.

    Parameters
    ----------
    api_key:
        Your API key.  Set the ``SHIPMENT_API_KEY`` environment variable
        and load it with ``os.environ["SHIPMENT_API_KEY"]`` rather than
        hard-coding it.
    base_url:
        Override the API base URL (useful for sandbox / self-hosted).
    timeout:
        Per-request timeout in seconds (default 30).
    max_retries:
        Number of automatic retries on 429 / 5xx responses (default 3).
    http_client:
        Inject a pre-configured ``httpx.Client`` (e.g. with a custom proxy
        or certificate bundle).  When provided, *timeout* is ignored.

    Examples
    --------
    Basic shipment submission::

        client = ShipmentClient(api_key="sk_live_...")
        shipment = client.shipments.create(
            CreateShipmentRequest(
                partner_id="acme-logistics",
                tracking_number="1Z999AA10123456784",
                origin=Origin(facility="LAX-01", country="US"),
                destination=Destination(postal_code="10001", country="US"),
                items=[ShipmentItem(sku="WIDGET-42", quantity=3)],
            )
        )
        print(shipment.id, shipment.status)

    Bulk CSV upload (FTP migration path)::

        batch = client.batches.create_from_csv("acme-logistics", shipments)
        result = client.batches.wait(batch.batch_id)
        if result.has_failures:
            for f in result.failures:
                print(f"Row {f.row}: {f.error.message}")

    Real-time SSE stream::

        for event in client.stream.shipments(partner_id="acme-logistics"):
            print(event.event_type, event.current_status)
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = _DEFAULT_TIMEOUT,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._transport = SyncTransport(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            http_client=http_client,
        )
        self.shipments = ShipmentsResource(self._transport)
        self.batches = BatchesResource(self._transport)
        self.stream = StreamResource(self._transport)
        self.webhooks = WebhooksResource(self._transport)

    def close(self) -> None:
        """Release the underlying HTTP connection pool."""
        self._transport.close()

    def __enter__(self) -> ShipmentClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class AsyncShipmentClient:
    """
    Asynchronous Shipment API client (``asyncio``).

    Drop-in async counterpart to :class:`ShipmentClient`.  All resource
    methods are coroutines; streaming methods are async generators.

    Parameters
    ----------
    api_key:
        Your API key.
    base_url:
        Override the API base URL.
    timeout:
        Per-request timeout in seconds (default 30).
    max_retries:
        Number of automatic retries on 429 / 5xx responses (default 3).
    http_client:
        Inject a pre-configured ``httpx.AsyncClient``.

    Examples
    --------
    ::

        async with AsyncShipmentClient(api_key="sk_live_...") as client:
            shipment = await client.shipments.create(request)

            async for event in client.stream.shipments():
                print(event.current_status)
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = _DEFAULT_TIMEOUT,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._transport = AsyncTransport(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            http_client=http_client,
        )
        self.shipments = AsyncShipmentsResource(self._transport)
        self.batches = AsyncBatchesResource(self._transport)
        self.stream = AsyncStreamResource(self._transport)
        self.webhooks = AsyncWebhooksResource(self._transport)

    async def aclose(self) -> None:
        """Release the underlying async HTTP connection pool."""
        await self._transport.aclose()

    async def __aenter__(self) -> AsyncShipmentClient:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()
