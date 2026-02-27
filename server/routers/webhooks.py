"""
Webhook registration endpoints
===============================

GET    /api/v1/partners/{partner_id}/webhooks
POST   /api/v1/partners/{partner_id}/webhooks
GET    /api/v1/partners/{partner_id}/webhooks/{webhook_id}
PATCH  /api/v1/partners/{partner_id}/webhooks/{webhook_id}
DELETE /api/v1/partners/{partner_id}/webhooks/{webhook_id}
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from ..auth import require_api_key
from ..schemas.webhook import CreateWebhookRequest, UpdateWebhookRequest, WebhookListOut
from ..store import store

router = APIRouter(prefix="/api/v1/partners", tags=["Webhooks"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/{partner_id}/webhooks", summary="List webhooks for a partner")
async def list_webhooks(
    partner_id: str,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    webhooks = store.list_webhooks(partner_id)
    # Strip the secret before returning
    safe = [{k: v for k, v in wh.items() if k != "secret"} for wh in webhooks]
    return JSONResponse({"data": safe, "total": len(safe)})


@router.post(
    "/{partner_id}/webhooks",
    status_code=status.HTTP_201_CREATED,
    summary="Register a new webhook",
)
async def create_webhook(
    partner_id: str,
    body: CreateWebhookRequest,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    now = _now()
    webhook = {
        "id": f"wh_{uuid.uuid4().hex[:10].upper()}",
        "partner_id": partner_id,
        "url": body.url,
        "events": [e.value for e in body.events],
        "secret": body.secret,
        "created_at": now,
        "updated_at": now,
    }
    store.save_webhook(partner_id, webhook)
    return JSONResponse(
        {k: v for k, v in webhook.items() if k != "secret"},
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/{partner_id}/webhooks/{webhook_id}", summary="Get a single webhook")
async def get_webhook(
    partner_id: str,
    webhook_id: str,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    wh = store.get_webhook(partner_id, webhook_id)
    if not wh:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Webhook '{webhook_id}' not found."}},
        )
    return JSONResponse({k: v for k, v in wh.items() if k != "secret"})


@router.patch("/{partner_id}/webhooks/{webhook_id}", summary="Partially update a webhook")
async def update_webhook(
    partner_id: str,
    webhook_id: str,
    body: UpdateWebhookRequest,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> JSONResponse:
    updates: dict = {"updated_at": _now()}
    if body.url is not None:
        updates["url"] = body.url
    if body.events is not None:
        updates["events"] = [e.value for e in body.events]
    if body.secret is not None:
        updates["secret"] = body.secret

    wh = store.update_webhook(partner_id, webhook_id, updates)
    if not wh:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Webhook '{webhook_id}' not found."}},
        )
    return JSONResponse({k: v for k, v in wh.items() if k != "secret"})


@router.delete(
    "/{partner_id}/webhooks/{webhook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a webhook registration",
)
async def delete_webhook(
    partner_id: str,
    webhook_id: str,
    _api_key: Annotated[str, Depends(require_api_key)],
) -> None:
    deleted = store.delete_webhook(partner_id, webhook_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "NOT_FOUND", "message": f"Webhook '{webhook_id}' not found."}},
        )
