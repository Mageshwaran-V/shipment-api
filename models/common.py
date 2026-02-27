"""Shared enumerations used across all model types."""
from __future__ import annotations

from enum import Enum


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
        """True once no further status transitions are possible."""
        return self in (self.DELIVERED, self.FAILED, self.CANCELLED)


class BatchStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"

    @property
    def is_done(self) -> bool:
        return self in (self.COMPLETED, self.COMPLETED_WITH_ERRORS, self.FAILED)


class WebhookEvent(str, Enum):
    SHIPMENT_RECEIVED = "shipment.received"
    SHIPMENT_STATUS_CHANGED = "shipment.status_changed"
    SHIPMENT_DELIVERED = "shipment.delivered"
    SHIPMENT_FAILED = "shipment.failed"
    BATCH_COMPLETED = "batch.completed"
    BATCH_COMPLETED_WITH_ERRORS = "batch.completed_with_errors"


# Error codes returned in structured error bodies
RETRYABLE_ERROR_CODES = {"PROCESSING_ERROR"}
NON_RETRYABLE_ERROR_CODES = {
    "INVALID_DESTINATION",
    "DUPLICATE",
    "MISSING_REQUIRED_FIELD",
    "WEIGHT_LIMIT_EXCEEDED",
    "PARTNER_NOT_FOUND",
}
