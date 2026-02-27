"""
Batch endpoints
===============

POST /api/v1/shipments/bulk  — Submit a JSON batch or CSV multipart upload
GET  /api/v1/batches/{id}    — Poll batch status
"""
from __future__ import annotations

import asyncio
import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse

from ..auth import require_api_key
from ..events import publish_event
from ..schemas.batch import BatchCreateRequest, BatchOut
from ..schemas.shipment import CreateShipmentRequest, DestinationIn, OriginIn, ShipmentItemIn
from ..store import store

router = APIRouter(prefix="/api/v1", tags=["Batches"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _process_batch(batch_id: str, requests: list[CreateShipmentRequest]) -> None:
    """Background coroutine — processes each row and updates the batch record."""
    await asyncio.sleep(0.05)  # simulate processing start

    succeeded = 0
    failures = []

    for i, req in enumerate(requests):
        try:
            ship_id = f"shp_{uuid.uuid4().hex[:10].upper()}"
            now = _now()
            ship = {
                "id": ship_id,
                "status": "received",
                "partner_id": req.partner_id,
                "tracking_number": req.tracking_number,
                "origin": req.origin.model_dump(),
                "destination": {k: v for k, v in req.destination.model_dump().items() if v is not None},
                "items": [
                    {k: v for k, v in item.model_dump().items() if v is not None}
                    for item in req.items
                ],
                "estimated_delivery": req.estimated_delivery.isoformat() if req.estimated_delivery else None,
                "metadata": req.metadata,
                "created_at": now,
                "updated_at": now,
                "timeline": [{"status": "received", "at": now, "location": None, "note": None}],
            }
            store.save_shipment(ship)
            await publish_event(
                "shipment.received",
                {"shipment_id": ship_id, "current_status": "received", "partner_id": req.partner_id},
            )
            succeeded += 1
        except Exception as exc:
            failures.append({
                "row": i + 1,
                "tracking_number": req.tracking_number,
                "error": {
                    "code": "PROCESSING_ERROR",
                    "message": str(exc),
                    "retryable": True,
                },
            })
        await asyncio.sleep(0)  # yield to event loop

    total = len(requests)
    has_failures = bool(failures)
    final_status = "completed_with_errors" if has_failures else "completed"

    store.update_batch(
        batch_id,
        {
            "status": final_status,
            "completed_at": _now(),  # already a string
            "summary": {"total": total, "succeeded": succeeded, "failed": len(failures)},
            "failures": failures,
        },
    )

    event_type = "batch.completed_with_errors" if has_failures else "batch.completed"
    await publish_event(event_type, {"batch_id": batch_id, "final_status": final_status})


def _build_batch_response(request: Request, batch_id: str, submitted: int) -> dict:
    base = str(request.base_url).rstrip("/")
    return {
        "batch_id": batch_id,
        "status": "processing",
        "submitted": submitted,
        "created_at": _now(),
        "status_url": f"{base}/api/v1/batches/{batch_id}",
    }


@router.post(
    "/shipments/bulk",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a batch of shipments (JSON or CSV multipart)",
)
async def create_batch(
    request: Request,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    content_type = request.headers.get("content-type", "")

    if "multipart/form-data" in content_type:
        # ── CSV multipart upload ──────────────────────────────────────────────
        form = await request.form()
        partner_id = form.get("partner_id")
        file_field = form.get("file")
        if not partner_id or not file_field:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error": {"code": "MISSING_REQUIRED_FIELD", "message": "Multipart form must include 'partner_id' and 'file'."}},
            )
        content = await file_field.read()
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        requests = []
        for row in reader:
            try:
                reqs_obj = CreateShipmentRequest(
                    partner_id=row.get("partner_id") or partner_id,
                    tracking_number=row["tracking_number"],
                    origin=OriginIn(facility=row["origin_facility"], country=row["origin_country"]),
                    destination=DestinationIn(
                        country=row["dest_country"],
                        postal_code=row.get("dest_postal_code") or None,
                    ),
                    items=[
                        ShipmentItemIn(
                            sku=row["sku"],
                            quantity=int(row["quantity"]),
                            weight_kg=float(row["weight_kg"]) if row.get("weight_kg") else None,
                        )
                    ],
                )
                requests.append(reqs_obj)
            except (KeyError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"error": {"code": "INVALID_CSV_ROW", "message": f"CSV parse error: {exc}"}},
                )
    else:
        # ── JSON body ─────────────────────────────────────────────────────────
        try:
            raw = await request.json()
            body = BatchCreateRequest(**raw)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error": {"code": "INVALID_BODY", "message": f"Invalid JSON body: {exc}"}},
            )
        if len(body.shipments) > 10000:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail={"error": {"code": "PAYLOAD_TOO_LARGE", "message": "Max 10 000 records per batch."}},
            )
        requests = body.shipments

    batch_id = f"bat_{uuid.uuid4().hex[:10].upper()}"
    now = _now()
    base = str(request.base_url).rstrip("/")
    batch_record = {
        "batch_id": batch_id,
        "status": "processing",
        "submitted": len(requests),
        "created_at": now,
        "status_url": f"{base}/api/v1/batches/{batch_id}",
        "summary": None,
        "failures": [],
    }
    store.save_batch(batch_record)

    # Process asynchronously in the background
    asyncio.create_task(_process_batch(batch_id, requests))

    return JSONResponse(content=batch_record, status_code=status.HTTP_202_ACCEPTED)


@router.get("/batches/{batch_id}", summary="Get batch status")
async def get_batch(
    batch_id: str,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    batch = store.get_batch(batch_id)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Batch '{batch_id}' not found."}},
        )
    return JSONResponse(content=batch, status_code=200)
