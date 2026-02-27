"""
Shipment endpoints
==================

POST   /api/v1/shipments                — Create a shipment
GET    /api/v1/shipments/{shipment_id}  — Get a shipment
DELETE /api/v1/shipments/{shipment_id}  — Cancel a shipment
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse

from ..auth import require_api_key
from ..events import publish_event
from ..schemas.shipment import CreateShipmentRequest, ShipmentOut
from ..store import store

router = APIRouter(prefix="/api/v1", tags=["Shipments"])


def _serialize(obj):
    """Recursively convert datetimes → ISO strings for JSON serialisation."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_serialize(v) for v in obj]
    return obj


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_shipment_out(ship: dict, base_url: str) -> dict:
    sid = ship["id"]
    return {
        **ship,
        "_links": {
            "self": {"href": f"{base_url}/api/v1/shipments/{sid}"},
            "events": {"href": f"{base_url}/api/v1/shipments/{sid}/events"},
            "cancel": {"href": f"{base_url}/api/v1/shipments/{sid}", "method": "DELETE"},
        },
    }


@router.post(
    "/shipments",
    status_code=status.HTTP_201_CREATED,
    summary="Submit a single shipment",
)
async def create_shipment(
    body: CreateShipmentRequest,
    request: Request,
    _api_key: Annotated[str, Depends(require_api_key)],
    idempotency_key: Annotated[Optional[str], Header()] = None,
) -> JSONResponse:
    ikey = idempotency_key or str(uuid.uuid4())

    # Idempotency check — return original if key was already used
    existing_id = store.check_idempotency(ikey)
    if existing_id:
        ship = store.get_shipment(existing_id)
        if ship:
            return JSONResponse(
                content=_build_shipment_out(ship, str(request.base_url).rstrip("/")),
                status_code=200,
                headers={"Idempotency-Replayed": "true"},
            )

    # Duplicate tracking number guard (no idempotency key supplied)
    if not idempotency_key and store.check_duplicate_tracking(
        body.partner_id, body.tracking_number
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "DUPLICATE",
                    "message": f"Tracking number '{body.tracking_number}' already exists for partner '{body.partner_id}'.",
                }
            },
        )

    now = _now()
    shipment_id = f"shp_{uuid.uuid4().hex[:10].upper()}"
    ship: dict = {
        "id": shipment_id,
        "status": "received",
        "partner_id": body.partner_id,
        "tracking_number": body.tracking_number,
        "origin": body.origin.model_dump(),
        "destination": {k: v for k, v in body.destination.model_dump().items() if v is not None},
        "items": [
            {k: v for k, v in item.model_dump().items() if v is not None}
            for item in body.items
        ],
        "estimated_delivery": body.estimated_delivery.isoformat() if body.estimated_delivery else None,
        "metadata": body.metadata,
        "created_at": now,
        "updated_at": now,
        "timeline": [{"status": "received", "at": now, "location": None, "note": None}],
    }
    store.save_shipment(ship)
    store.set_idempotency(ikey, shipment_id)

    await publish_event(
        "shipment.received",
        {"shipment_id": shipment_id, "current_status": "received", "partner_id": body.partner_id},
    )

    return JSONResponse(
        content=_build_shipment_out(ship, str(request.base_url).rstrip("/")),
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/shipments/{shipment_id}", summary="Get a shipment by ID")
async def get_shipment(
    shipment_id: str,
    request: Request,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    ship = store.get_shipment(shipment_id)
    if not ship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Shipment '{shipment_id}' not found."}},
        )
    return JSONResponse(
        content=_build_shipment_out(ship, str(request.base_url).rstrip("/")),
        status_code=200,
    )


@router.delete(
    "/shipments/{shipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancel a shipment",
)
async def cancel_shipment(
    shipment_id: str,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> None:
    ship = store.get_shipment(shipment_id)
    if not ship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Shipment '{shipment_id}' not found."}},
        )

    current = ship["status"]
    if current in ("in_transit", "out_for_delivery", "delivered", "failed", "cancelled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": {
                    "code": "CANNOT_CANCEL",
                    "message": f"Shipment in status '{current}' cannot be cancelled.",
                }
            },
        )

    store.update_shipment_status(shipment_id, "cancelled")
    await publish_event(
        "shipment.status_changed",
        {"shipment_id": shipment_id, "current_status": "cancelled", "previous_status": current},
    )
