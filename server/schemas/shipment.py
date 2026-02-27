"""Pydantic schemas for shipment endpoints."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class ShipmentStatus(str, Enum):
    RECEIVED = "received"
    PROCESSING = "processing"
    VALIDATED = "validated"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in (self.DELIVERED, self.FAILED, self.CANCELLED)


# ── Sub-schemas ────────────────────────────────────────────────────────────────

class OriginIn(BaseModel):
    facility: str
    country: str = Field(..., min_length=2, max_length=2, description="ISO 3166-1 alpha-2")


class DestinationIn(BaseModel):
    country: str = Field(..., min_length=2, max_length=2)
    postal_code: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None


class ShipmentItemIn(BaseModel):
    sku: str
    quantity: int = Field(..., ge=1)
    weight_kg: Optional[float] = Field(None, gt=0)
    description: Optional[str] = None


# ── Request ────────────────────────────────────────────────────────────────────

class CreateShipmentRequest(BaseModel):
    partner_id: str
    tracking_number: str
    origin: OriginIn
    destination: DestinationIn
    items: list[ShipmentItemIn] = Field(..., min_length=1)
    estimated_delivery: Optional[datetime] = None
    metadata: dict[str, str] = Field(default_factory=dict)


# ── Response ───────────────────────────────────────────────────────────────────

class TimelineEntryOut(BaseModel):
    status: str
    at: datetime
    location: Optional[str] = None
    note: Optional[str] = None


class ShipmentLinksOut(BaseModel):
    self: dict[str, str]
    events: Optional[dict[str, str]] = None
    cancel: Optional[dict[str, Any]] = None


class ShipmentOut(BaseModel):
    id: str
    status: str
    partner_id: str
    tracking_number: str
    origin: dict[str, str]
    destination: dict[str, Any]
    items: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    estimated_delivery: Optional[datetime] = None
    timeline: list[TimelineEntryOut] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    _links: Optional[ShipmentLinksOut] = None

    model_config = {"populate_by_name": True}
