"""
Shipment Integration API — FastAPI server
=========================================

Replaces the legacy FTP-based CSV batch exchange with a real-time REST API.

Run locally:
    cd shipment_sdk/server
    uvicorn main:app --reload --host 0.0.0.0 --port 8000

Interactive docs:
    http://localhost:8000/docs        (Swagger UI)
    http://localhost:8000/redoc       (ReDoc)

Default test API key: sk_test_demo
Override via: SHIPMENT_API_KEYS=key1,key2 uvicorn main:app ...
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .routers import batches, shipments, stream, webhooks

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Shipment API server starting up…")
    yield
    logger.info("Shipment API server shutting down…")


app = FastAPI(
    title="Shipment Integration API",
    description=(
        "REST API for real-time shipment tracking — replaces legacy FTP CSV exchange.\n\n"
        "## Authentication\n"
        "Click the **Authorize** button (🔒) and enter your API key.\n\n"
        "| Environment | Key |\n"
        "|-------------|-----|\n"
        "| Demo / local | `sk_test_demo` |\n"
        "| Production | Contact Platform Engineering |\n\n"
        "The key is sent as the `X-API-Key` request header on every call.\n\n"
        "## Real-time streaming\n"
        "Connect to `GET /api/v1/stream/shipments` for a live Server-Sent Events feed."
    ),
    version="1.0.0",
    contact={"name": "Platform Engineering", "email": "api@example.com"},
    license_info={"name": "Proprietary"},
    lifespan=lifespan,
    # Attach the security scheme globally so Swagger UI shows the Authorize button
    swagger_ui_parameters={"persistAuthorization": True},
)

# ── Middleware ─────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-Id", "Retry-After", "Idempotency-Replayed"],
)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    import uuid
    request_id = request.headers.get("X-Request-Id", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    return response


# ── Routers ────────────────────────────────────────────────────────────────────

app.include_router(shipments.router)
app.include_router(batches.router)
app.include_router(webhooks.router)
app.include_router(stream.router)


# ── Health / meta ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["Meta"], summary="Health check")
async def health() -> dict:
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/", tags=["Meta"], include_in_schema=False)
async def root():
    return JSONResponse(
        {
            "service": "Shipment Integration API",
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/health",
        }
    )


# ── Global exception handler ───────────────────────────────────────────────────

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
            }
        },
    )
