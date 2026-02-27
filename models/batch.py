"""Batch submission models."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .shipment import _parse_dt

from .common import BatchStatus
from .shipment import ShipmentError


@dataclass
class BatchSummary:
    total: int
    succeeded: int
    failed: int

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BatchSummary:
        return cls(
            total=data["total"],
            succeeded=data["succeeded"],
            failed=data["failed"],
        )


@dataclass
class BatchFailure:
    row: int
    tracking_number: str
    error: ShipmentError

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BatchFailure:
        return cls(
            row=data["row"],
            tracking_number=data["tracking_number"],
            error=ShipmentError.from_dict(data["error"]),
        )


@dataclass
class Batch:
    batch_id: str
    status: BatchStatus
    submitted: int
    status_url: str
    created_at: datetime
    summary: BatchSummary | None = None
    failures: list[BatchFailure] = field(default_factory=list)
    completed_at: datetime | None = None
    estimated_completion: datetime | None = None

    @property
    def is_done(self) -> bool:
        return self.status.is_done

    @property
    def has_failures(self) -> bool:
        return self.status == BatchStatus.COMPLETED_WITH_ERRORS

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Batch:
        return cls(
            batch_id=data["batch_id"],
            status=BatchStatus(data["status"]),
            submitted=data["submitted"],
            status_url=data["status_url"],
            created_at=_parse_dt(data["created_at"]),
            summary=(
                BatchSummary.from_dict(data["summary"]) if data.get("summary") else None
            ),
            failures=[BatchFailure.from_dict(f) for f in data.get("failures", [])],
            completed_at=(
                _parse_dt(data["completed_at"]) if data.get("completed_at") else None
            ),
            estimated_completion=(
                _parse_dt(data["estimated_completion"])
                if data.get("estimated_completion")
                else None
            ),
        )
