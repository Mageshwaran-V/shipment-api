"""Webhook registration resource."""
from __future__ import annotations

from .._http import AsyncTransport, SyncTransport
from ..models.webhook import CreateWebhookRequest, UpdateWebhookRequest, Webhook


class WebhooksResource:
    """Sync webhooks resource — use via ``ShipmentClient.webhooks``."""

    def __init__(self, transport: SyncTransport) -> None:
        self._t = transport

    def list(self, partner_id: str) -> list[Webhook]:
        """Return all registered webhooks for *partner_id*."""
        response = self._t.request("GET", f"/partners/{partner_id}/webhooks")
        return [Webhook.from_dict(w) for w in response.json().get("data", [])]

    def create(self, partner_id: str, request: CreateWebhookRequest) -> Webhook:
        """
        Register a new webhook endpoint.

        Parameters
        ----------
        partner_id:
            The partner to associate this webhook with.
        request:
            Endpoint URL, events to subscribe to, and signing secret.

        Returns
        -------
        Webhook
            The registered webhook.  The ``secret`` field is write-only and
            will not be returned in this or future GET responses.
        """
        response = self._t.request(
            "POST",
            f"/partners/{partner_id}/webhooks",
            json=request.to_dict(),
            retryable=False,
        )
        return Webhook.from_dict(response.json())

    def get(self, partner_id: str, webhook_id: str) -> Webhook:
        """Retrieve a specific webhook by ID."""
        response = self._t.request(
            "GET", f"/partners/{partner_id}/webhooks/{webhook_id}"
        )
        return Webhook.from_dict(response.json())

    def update(
        self,
        partner_id: str,
        webhook_id: str,
        request: UpdateWebhookRequest,
    ) -> Webhook:
        """
        Partially update a webhook (PATCH semantics — only supplied fields change).

        Common use case: rotate the signing secret::

            client.webhooks.update(
                "acme",
                "wh_3XQ8RTVN",
                UpdateWebhookRequest(secret="whsec_newrotatedsecret"),
            )
        """
        response = self._t.request(
            "PATCH",
            f"/partners/{partner_id}/webhooks/{webhook_id}",
            json=request.to_dict(),
            retryable=False,
        )
        return Webhook.from_dict(response.json())

    def delete(self, partner_id: str, webhook_id: str) -> None:
        """Permanently delete a webhook registration."""
        self._t.request(
            "DELETE",
            f"/partners/{partner_id}/webhooks/{webhook_id}",
            retryable=False,
        )


class AsyncWebhooksResource:
    """Async webhooks resource — use via ``AsyncShipmentClient.webhooks``."""

    def __init__(self, transport: AsyncTransport) -> None:
        self._t = transport

    async def list(self, partner_id: str) -> list[Webhook]:
        response = await self._t.request("GET", f"/partners/{partner_id}/webhooks")
        return [Webhook.from_dict(w) for w in response.json().get("data", [])]

    async def create(self, partner_id: str, request: CreateWebhookRequest) -> Webhook:
        response = await self._t.request(
            "POST",
            f"/partners/{partner_id}/webhooks",
            json=request.to_dict(),
            retryable=False,
        )
        return Webhook.from_dict(response.json())

    async def get(self, partner_id: str, webhook_id: str) -> Webhook:
        response = await self._t.request(
            "GET", f"/partners/{partner_id}/webhooks/{webhook_id}"
        )
        return Webhook.from_dict(response.json())

    async def update(
        self,
        partner_id: str,
        webhook_id: str,
        request: UpdateWebhookRequest,
    ) -> Webhook:
        response = await self._t.request(
            "PATCH",
            f"/partners/{partner_id}/webhooks/{webhook_id}",
            json=request.to_dict(),
            retryable=False,
        )
        return Webhook.from_dict(response.json())

    async def delete(self, partner_id: str, webhook_id: str) -> None:
        await self._t.request(
            "DELETE",
            f"/partners/{partner_id}/webhooks/{webhook_id}",
            retryable=False,
        )
