"""Webhook registration and delivery payload models."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .common import WebhookEvent, ShipmentStatus
from .shipment import _parse_dt


@dataclass
class Webhook:
    id: str
    partner_id: str
    url: str
    events: list[WebhookEvent]
    created_at: datetime
    description: str | None = None
    last_triggered_at: datetime | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Webhook:
        return cls(
            id=data["id"],
            partner_id=data["partner_id"],
            url=data["url"],
            events=[WebhookEvent(e) for e in data["events"]],
            created_at=_parse_dt(data["created_at"]),
            description=data.get("description"),
            last_triggered_at=(
                _parse_dt(data["last_triggered_at"])
                if data.get("last_triggered_at")
                else None
            ),
        )


@dataclass
class CreateWebhookRequest:
    url: str
    events: list[WebhookEvent]
    secret: str
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "url": self.url,
            "events": [e.value for e in self.events],
            "secret": self.secret,
        }
        if self.description is not None:
            d["description"] = self.description
        return d


@dataclass
class UpdateWebhookRequest:
    url: str | None = None
    events: list[WebhookEvent] | None = None
    secret: str | None = None
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.url is not None:
            d["url"] = self.url
        if self.events is not None:
            d["events"] = [e.value for e in self.events]
        if self.secret is not None:
            d["secret"] = self.secret
        if self.description is not None:
            d["description"] = self.description
        return d


@dataclass
class WebhookDelivery:
    """
    Parsed payload received at the partner's webhook endpoint.

    Use ``WebhookVerifier.verify()`` before constructing this object
    to ensure the ``X-Signature-256`` header is authentic.
    """

    event: WebhookEvent
    occurred_at: datetime
    raw: dict[str, Any]
    shipment_id: str | None = None
    batch_id: str | None = None
    current_status: ShipmentStatus | None = None
    previous_status: ShipmentStatus | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WebhookDelivery:
        return cls(
            event=WebhookEvent(data["event"]),
            occurred_at=_parse_dt(data["occurred_at"]),
            raw=data,
            shipment_id=data.get("shipment_id"),
            batch_id=data.get("batch_id"),
            current_status=(
                ShipmentStatus(data["current_status"])
                if data.get("current_status")
                else None
            ),
            previous_status=(
                ShipmentStatus(data["previous_status"])
                if data.get("previous_status")
                else None
            ),
        )
