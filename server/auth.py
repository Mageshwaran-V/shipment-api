"""API key authentication dependency."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

# In production load from a secrets manager / database.
# For the demo we accept any non-empty key or keys listed in the env var.
_VALID_KEYS: set[str] = set(
    filter(None, os.getenv("SHIPMENT_API_KEYS", "sk_test_demo").split(","))
)

# This object registers the "ApiKeyAuth" security scheme in the OpenAPI spec.
# Swagger UI reads it and shows the Authorize button + padlock on each endpoint.
api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="ApiKeyAuth",
    description="Enter your API key. Demo key: **sk_test_demo**",
    auto_error=False,
)


def require_api_key(x_api_key: Optional[str] = Security(api_key_header)) -> str:
    """FastAPI dependency that validates the X-API-Key header."""
    if not x_api_key or x_api_key not in _VALID_KEYS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": {
                    "code": "INVALID_API_KEY",
                    "message": "Missing or invalid X-API-Key header.",
                }
            },
        )
    return x_api_key
