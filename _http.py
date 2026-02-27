"""
HTTP transport layer — shared by sync and async clients.

Responsibilities:
  - Inject authentication headers
  - Deserialise API errors into typed exceptions
  - Retry 429 / 5xx with exponential back-off + jitter
  - Expose streaming context managers for SSE endpoints
"""
from __future__ import annotations

import random
import time
from contextlib import asynccontextmanager, contextmanager
from typing import Any, AsyncIterator, Iterator

import httpx

from ._exceptions import (
    AuthenticationError,
    ConflictError,
    ConnectionError,
    NotFoundError,
    PayloadTooLargeError,
    PermissionError,
    RateLimitError,
    ServerError,
    ShipmentAPIError,
    ValidationError,
)

_DEFAULT_BASE_URL = "https://api.example.com/api/v1"
_DEFAULT_TIMEOUT = 30.0
_DEFAULT_MAX_RETRIES = 3
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _parse_error(response: httpx.Response) -> ShipmentAPIError:
    """Map an error response to the appropriate exception type."""
    try:
        body = response.json()
        err = body.get("error", {})
        message = err.get("message", response.text or f"HTTP {response.status_code}")
        request_id = err.get("request_id") or response.headers.get("X-Request-Id")
    except Exception:
        body = None
        message = response.text or f"HTTP {response.status_code}"
        request_id = response.headers.get("X-Request-Id")

    kwargs: dict[str, Any] = {
        "status_code": response.status_code,
        "request_id": request_id,
        "body": body,
    }

    status = response.status_code
    if status == 401:
        return AuthenticationError(message, **kwargs)
    if status == 403:
        return PermissionError(message, **kwargs)
    if status == 404:
        return NotFoundError(message, **kwargs)
    if status == 409:
        return ConflictError(message, **kwargs)
    if status in (400, 422):
        field_errors = (body or {}).get("error", {}).get("field_errors", [])
        return ValidationError(message, field_errors=field_errors, **kwargs)
    if status == 413:
        return PayloadTooLargeError(message, **kwargs)
    if status == 429:
        retry_after_raw = response.headers.get("Retry-After")
        retry_after = int(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else None
        return RateLimitError(message, retry_after=retry_after, **kwargs)
    if status >= 500:
        return ServerError(message, **kwargs)
    return ShipmentAPIError(message, **kwargs)


def _backoff(attempt: int, retry_after: int | None = None) -> float:
    """Exponential back-off with jitter, or honour Retry-After."""
    if retry_after is not None:
        return float(retry_after)
    return min(2 ** attempt + random.uniform(0, 1), 60.0)


# ── Sync transport ─────────────────────────────────────────────────────────────

class SyncTransport:
    def __init__(
        self,
        api_key: str,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = _DEFAULT_TIMEOUT,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._max_retries = max_retries
        self._client = http_client or httpx.Client(
            base_url=base_url,
            timeout=timeout,
        )

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"X-API-Key": self._api_key}
        if extra:
            headers.update(extra)
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        retryable: bool = True,
        **kwargs: Any,
    ) -> httpx.Response:
        merged_headers = self._auth_headers(headers)
        last_exc: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.request(
                    method, path, headers=merged_headers, **kwargs
                )
            except httpx.ConnectError as exc:
                last_exc = exc
                if not retryable or attempt >= self._max_retries:
                    raise ConnectionError(str(exc)) from exc
                time.sleep(_backoff(attempt))
                continue
            except httpx.TimeoutException as exc:
                last_exc = exc
                if not retryable or attempt >= self._max_retries:
                    raise ConnectionError(f"Request timed out: {exc}") from exc
                time.sleep(_backoff(attempt))
                continue

            if response.is_success:
                return response

            if retryable and response.status_code in _RETRYABLE_STATUS and attempt < self._max_retries:
                retry_after = None
                if response.status_code == 429:
                    raw = response.headers.get("Retry-After")
                    retry_after = int(raw) if raw and raw.isdigit() else None
                time.sleep(_backoff(attempt, retry_after))
                continue

            raise _parse_error(response)

        # Should not reach here, but satisfy the type checker
        if last_exc:
            raise ConnectionError(str(last_exc)) from last_exc
        raise ShipmentAPIError("Unexpected retry loop exit")

    @contextmanager
    def stream(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> Iterator[httpx.Response]:
        merged_headers = self._auth_headers(headers)
        merged_headers["Accept"] = "text/event-stream"
        merged_headers["Cache-Control"] = "no-cache"
        try:
            with self._client.stream(method, path, headers=merged_headers, **kwargs) as response:
                if not response.is_success:
                    response.read()
                    raise _parse_error(response)
                yield response
        except httpx.ConnectError as exc:
            raise ConnectionError(str(exc)) from exc

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> SyncTransport:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


# ── Async transport ────────────────────────────────────────────────────────────

class AsyncTransport:
    def __init__(
        self,
        api_key: str,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = _DEFAULT_TIMEOUT,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._max_retries = max_retries
        self._client = http_client or httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
        )

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"X-API-Key": self._api_key}
        if extra:
            headers.update(extra)
        return headers

    async def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        retryable: bool = True,
        **kwargs: Any,
    ) -> httpx.Response:
        merged_headers = self._auth_headers(headers)
        last_exc: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.request(
                    method, path, headers=merged_headers, **kwargs
                )
            except httpx.ConnectError as exc:
                last_exc = exc
                if not retryable or attempt >= self._max_retries:
                    raise ConnectionError(str(exc)) from exc
                await _async_sleep(_backoff(attempt))
                continue
            except httpx.TimeoutException as exc:
                last_exc = exc
                if not retryable or attempt >= self._max_retries:
                    raise ConnectionError(f"Request timed out: {exc}") from exc
                await _async_sleep(_backoff(attempt))
                continue

            if response.is_success:
                return response

            if retryable and response.status_code in _RETRYABLE_STATUS and attempt < self._max_retries:
                retry_after = None
                if response.status_code == 429:
                    raw = response.headers.get("Retry-After")
                    retry_after = int(raw) if raw and raw.isdigit() else None
                await _async_sleep(_backoff(attempt, retry_after))
                continue

            raise _parse_error(response)

        if last_exc:
            raise ConnectionError(str(last_exc)) from last_exc
        raise ShipmentAPIError("Unexpected retry loop exit")

    @asynccontextmanager
    async def stream(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[httpx.Response]:
        merged_headers = self._auth_headers(headers)
        merged_headers["Accept"] = "text/event-stream"
        merged_headers["Cache-Control"] = "no-cache"
        try:
            async with self._client.stream(method, path, headers=merged_headers, **kwargs) as response:
                if not response.is_success:
                    await response.aread()
                    raise _parse_error(response)
                yield response
        except httpx.ConnectError as exc:
            raise ConnectionError(str(exc)) from exc

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> AsyncTransport:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)
