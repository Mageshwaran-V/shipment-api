"""Shipment request/response models."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def _parse_dt(s: str) -> datetime:
    """Parse ISO-8601 datetime strings, handling the 'Z' suffix on Python < 3.11."""
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

from .common import ShipmentStatus, WebhookEvent


# ── Sub-objects ────────────────────────────────────────────────────────────────

@dataclass
class Origin:
    facility: str
    country: str  # ISO 3166-1 alpha-2

    def to_dict(self) -> dict[str, Any]:
        return {"facility": self.facility, "country": self.country}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Origin:
        return cls(facility=data["facility"], country=data["country"])


@dataclass
class Destination:
    country: str  # ISO 3166-1 alpha-2
    postal_code: str | None = None
    city: str | None = None
    state: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"country": self.country}
        if self.postal_code is not None:
            d["postal_code"] = self.postal_code
        if self.city is not None:
            d["city"] = self.city
        if self.state is not None:
            d["state"] = self.state
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Destination:
        return cls(
            country=data["country"],
            postal_code=data.get("postal_code"),
            city=data.get("city"),
            state=data.get("state"),
        )


@dataclass
class ShipmentItem:
    sku: str
    quantity: int
    weight_kg: float | None = None
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"sku": self.sku, "quantity": self.quantity}
        if self.weight_kg is not None:
            d["weight_kg"] = self.weight_kg
        if self.description is not None:
            d["description"] = self.description
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ShipmentItem:
        return cls(
            sku=data["sku"],
            quantity=int(data["quantity"]),
            weight_kg=float(data["weight_kg"]) if data.get("weight_kg") is not None else None,
            description=data.get("description"),
        )


@dataclass
class ShipmentError:
    code: str
    message: str
    retryable: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ShipmentError:
        return cls(
            code=data["code"],
            message=data["message"],
            retryable=bool(data.get("retryable", False)),
        )


@dataclass
class TimelineEntry:
    status: ShipmentStatus
    at: datetime
    location: str | None = None
    note: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimelineEntry:
        return cls(
            status=ShipmentStatus(data["status"]),
            at=_parse_dt(data["at"]),
            location=data.get("location"),
            note=data.get("note"),
        )


@dataclass
class ShipmentLinks:
    self_url: str
    events_url: str | None = None
    cancel_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ShipmentLinks:
        return cls(
            self_url=data["self"]["href"],
            events_url=(data.get("events") or {}).get("href"),
            cancel_url=(data.get("cancel") or {}).get("href"),
        )


# ── Core response model ────────────────────────────────────────────────────────

@dataclass
class Shipment:
    id: str
    status: ShipmentStatus
    partner_id: str
    tracking_number: str
    origin: Origin
    destination: Destination
    items: list[ShipmentItem]
    created_at: datetime
    updated_at: datetime
    estimated_delivery: datetime | None = None
    error: ShipmentError | None = None
    timeline: list[TimelineEntry] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    links: ShipmentLinks | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Shipment:
        return cls(
            id=data["id"],
            status=ShipmentStatus(data["status"]),
            partner_id=data["partner_id"],
            tracking_number=data["tracking_number"],
            origin=Origin.from_dict(data["origin"]),
            destination=Destination.from_dict(data["destination"]),
            items=[ShipmentItem.from_dict(i) for i in data.get("items", [])],
            created_at=_parse_dt(data["created_at"]),
            updated_at=_parse_dt(data["updated_at"]),
            estimated_delivery=(
                _parse_dt(data["estimated_delivery"])
                if data.get("estimated_delivery")
                else None
            ),
            error=ShipmentError.from_dict(data["error"]) if data.get("error") else None,
            timeline=[TimelineEntry.from_dict(e) for e in data.get("timeline", [])],
            metadata=data.get("metadata", {}),
            links=ShipmentLinks.from_dict(data["_links"]) if data.get("_links") else None,
        )


# ── Request model ──────────────────────────────────────────────────────────────

@dataclass
class CreateShipmentRequest:
    partner_id: str
    tracking_number: str
    origin: Origin
    destination: Destination
    items: list[ShipmentItem]
    estimated_delivery: datetime | None = None
    metadata: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "partner_id": self.partner_id,
            "tracking_number": self.tracking_number,
            "origin": self.origin.to_dict(),
            "destination": self.destination.to_dict(),
            "items": [i.to_dict() for i in self.items],
        }
        if self.estimated_delivery is not None:
            d["estimated_delivery"] = self.estimated_delivery.isoformat()
        if self.metadata:
            d["metadata"] = self.metadata
        return d

    @classmethod
    def to_csv_row(cls, req: CreateShipmentRequest) -> dict[str, str]:
        """Serialise to a flat dict for CSV bulk upload (migration path)."""
        row: dict[str, str] = {
            "partner_id": req.partner_id,
            "tracking_number": req.tracking_number,
            "origin_facility": req.origin.facility,
            "origin_country": req.origin.country,
            "dest_country": req.destination.country,
        }
        if req.destination.postal_code:
            row["dest_postal_code"] = req.destination.postal_code
        if req.items:
            first = req.items[0]
            row["sku"] = first.sku
            row["quantity"] = str(first.quantity)
            if first.weight_kg is not None:
                row["weight_kg"] = str(first.weight_kg)
        if req.estimated_delivery:
            row["estimated_delivery"] = req.estimated_delivery.isoformat()
        return row

    @staticmethod
    def batch_to_csv(requests: list[CreateShipmentRequest]) -> bytes:
        """Convert a list of requests to CSV bytes for the multipart bulk endpoint."""
        if not requests:
            raise ValueError("requests must not be empty")
        fieldnames = [
            "partner_id", "tracking_number",
            "origin_facility", "origin_country",
            "dest_country", "dest_postal_code",
            "sku", "quantity", "weight_kg", "estimated_delivery",
        ]
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for req in requests:
            writer.writerow(CreateShipmentRequest.to_csv_row(req))
        return buf.getvalue().encode()


# ── SSE event model ────────────────────────────────────────────────────────────

@dataclass
class ShipmentEvent:
    """A parsed Server-Sent Event for a shipment status transition."""

    event_id: str
    event_type: WebhookEvent
    shipment_id: str
    current_status: ShipmentStatus
    occurred_at: datetime
    previous_status: ShipmentStatus | None = None
    location: str | None = None

    @classmethod
    def from_sse(cls, event_type: str, event_id: str, data: dict[str, Any]) -> ShipmentEvent:
        return cls(
            event_id=event_id,
            event_type=WebhookEvent(event_type),
            shipment_id=data["shipment_id"],
            current_status=ShipmentStatus(data["current_status"]),
            previous_status=(
                ShipmentStatus(data["previous_status"])
                if data.get("previous_status")
                else None
            ),
            occurred_at=_parse_dt(data["occurred_at"]),
            location=data.get("location"),
        )
