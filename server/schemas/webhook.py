"""Pydantic schemas for webhook endpoints."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, HttpUrl, Field


class WebhookEvent(str, Enum):
    SHIPMENT_RECEIVED = "shipment.received"
    SHIPMENT_STATUS_CHANGED = "shipment.status_changed"
    SHIPMENT_DELIVERED = "shipment.delivered"
    SHIPMENT_FAILED = "shipment.failed"
    BATCH_COMPLETED = "batch.completed"
    BATCH_COMPLETED_WITH_ERRORS = "batch.completed_with_errors"


class CreateWebhookRequest(BaseModel):
    url: str
    events: list[WebhookEvent] = Field(..., min_length=1)
    secret: str = Field(..., min_length=16)


class UpdateWebhookRequest(BaseModel):
    url: Optional[str] = None
    events: Optional[list[WebhookEvent]] = None
    secret: Optional[str] = Field(None, min_length=16)


class WebhookOut(BaseModel):
    id: str
    partner_id: str
    url: str
    events: list[str]
    created_at: datetime
    updated_at: Optional[datetime] = None


class WebhookListOut(BaseModel):
    data: list[WebhookOut]
    total: int
