"""Pydantic schemas for batch endpoints."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

from .shipment import CreateShipmentRequest


class BatchStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class BatchCreateRequest(BaseModel):
    partner_id: str
    shipments: list[CreateShipmentRequest] = Field(..., min_length=1, max_length=10000)


class BatchFailureOut(BaseModel):
    row: int
    tracking_number: str
    error: dict[str, Any]


class BatchSummaryOut(BaseModel):
    total: int
    succeeded: int
    failed: int


class BatchOut(BaseModel):
    batch_id: str
    status: str
    submitted: int
    status_url: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    estimated_completion: Optional[datetime] = None
    summary: Optional[BatchSummaryOut] = None
    failures: list[BatchFailureOut] = Field(default_factory=list)
