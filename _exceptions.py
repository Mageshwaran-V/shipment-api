"""
Exception hierarchy for the Shipment API client.

Every exception carries the HTTP status code, request ID (for support tickets),
and the raw response body so callers have full context without re-fetching.
"""
from __future__ import annotations

from typing import Any


class ShipmentAPIError(Exception):
    """Base class for all Shipment API errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        request_id: str | None = None,
        body: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.request_id = request_id
        self.body = body

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}("
            f"status_code={self.status_code!r}, "
            f"request_id={self.request_id!r}, "
            f"message={str(self)!r})"
        )


class AuthenticationError(ShipmentAPIError):
    """401 — Missing or invalid API key / bearer token."""


class PermissionError(ShipmentAPIError):
    """403 — Credentials are valid but lack access to this resource."""


class NotFoundError(ShipmentAPIError):
    """404 — The requested resource does not exist."""


class ConflictError(ShipmentAPIError):
    """409 — Duplicate tracking number. Use an Idempotency-Key to suppress."""


class ValidationError(ShipmentAPIError):
    """400 / 422 — Request body failed schema or business-rule validation."""

    def __init__(
        self,
        message: str,
        *,
        field_errors: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        self.field_errors: list[dict[str, Any]] = field_errors or []


class PayloadTooLargeError(ShipmentAPIError):
    """413 — Batch exceeds the 10 000-record / 50 MB limit."""


class RateLimitError(ShipmentAPIError):
    """429 — Rate limit hit. ``retry_after`` is seconds until the window resets."""

    def __init__(
        self,
        message: str,
        *,
        retry_after: int | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        self.retry_after: int | None = retry_after


class ServerError(ShipmentAPIError):
    """5xx — The API server encountered an unexpected error."""


class ConnectionError(ShipmentAPIError):
    """Network-level failure (DNS, TCP, TLS) before a response was received."""


class SSEError(ShipmentAPIError):
    """Malformed or unexpectedly closed Server-Sent Events stream."""


class WebhookSignatureError(ShipmentAPIError):
    """HMAC-SHA256 signature on the incoming webhook does not match the secret."""
