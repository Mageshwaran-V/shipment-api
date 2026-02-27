"""
SDK test suite using respx to mock httpx at the transport layer.

Run with:  pytest shipment_sdk/tests/
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timezone

import httpx
import pytest
import respx

from shipment_sdk import (
    AsyncShipmentClient,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ShipmentClient,
    ValidationError,
    WebhookSignatureError,
    WebhookVerifier,
)
from shipment_sdk.models import (
    BatchStatus,
    CreateShipmentRequest,
    CreateWebhookRequest,
    Destination,
    Origin,
    Shipment,
    ShipmentItem,
    ShipmentStatus,
    WebhookEvent,
)

# ── Fixtures ───────────────────────────────────────────────────────────────────

BASE = "https://api.example.com/api/v1"
API_KEY = "sk_test_abc123"


def _shipment_body(status: str = "received") -> dict:
    return {
        "id": "shp_TEST01",
        "status": status,
        "partner_id": "acme-logistics",
        "tracking_number": "1Z999AA10123456784",
        "origin": {"facility": "LAX-01", "country": "US"},
        "destination": {"postal_code": "10001", "country": "US"},
        "items": [{"sku": "WIDGET-42", "quantity": 3, "weight_kg": 1.2}],
        "created_at": "2026-02-27T10:32:00Z",
        "updated_at": "2026-02-27T10:32:00Z",
        "timeline": [{"status": status, "at": "2026-02-27T10:32:00Z"}],
        "_links": {
            "self": {"href": f"{BASE}/shipments/shp_TEST01"},
            "events": {"href": f"{BASE}/shipments/shp_TEST01/events"},
            "cancel": {"href": f"{BASE}/shipments/shp_TEST01", "method": "DELETE"},
        },
    }


def _make_request() -> CreateShipmentRequest:
    return CreateShipmentRequest(
        partner_id="acme-logistics",
        tracking_number="1Z999AA10123456784",
        origin=Origin(facility="LAX-01", country="US"),
        destination=Destination(postal_code="10001", country="US"),
        items=[ShipmentItem(sku="WIDGET-42", quantity=3, weight_kg=1.2)],
    )


@pytest.fixture
def sync_client():
    http = httpx.Client(base_url=BASE)
    with ShipmentClient(api_key=API_KEY, http_client=http) as c:
        yield c


@pytest.fixture
def async_client():
    http = httpx.AsyncClient(base_url=BASE)
    return AsyncShipmentClient(api_key=API_KEY, http_client=http)


# ── Shipments — sync ───────────────────────────────────────────────────────────

class TestShipmentsSync:
    @respx.mock
    def test_create_returns_shipment(self, sync_client):
        respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(201, json=_shipment_body())
        )
        shipment = sync_client.shipments.create(_make_request())

        assert shipment.id == "shp_TEST01"
        assert shipment.status == ShipmentStatus.RECEIVED
        assert shipment.partner_id == "acme-logistics"
        assert len(shipment.items) == 1
        assert shipment.items[0].sku == "WIDGET-42"

    @respx.mock
    def test_create_auto_generates_idempotency_key(self, sync_client):
        route = respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(201, json=_shipment_body())
        )
        sync_client.shipments.create(_make_request())
        assert "Idempotency-Key" in route.calls[0].request.headers

    @respx.mock
    def test_create_uses_supplied_idempotency_key(self, sync_client):
        route = respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(201, json=_shipment_body())
        )
        sync_client.shipments.create(_make_request(), idempotency_key="my-key-42")
        assert route.calls[0].request.headers["Idempotency-Key"] == "my-key-42"

    @respx.mock
    def test_get_returns_shipment(self, sync_client):
        respx.get(f"{BASE}/shipments/shp_TEST01").mock(
            return_value=httpx.Response(200, json=_shipment_body("in_transit"))
        )
        shipment = sync_client.shipments.get("shp_TEST01")
        assert shipment.status == ShipmentStatus.IN_TRANSIT

    @respx.mock
    def test_get_not_found_raises(self, sync_client):
        respx.get(f"{BASE}/shipments/shp_GONE").mock(
            return_value=httpx.Response(
                404, json={"error": {"code": "NOT_FOUND", "message": "Not found"}}
            )
        )
        with pytest.raises(NotFoundError) as exc_info:
            sync_client.shipments.get("shp_GONE")
        assert exc_info.value.status_code == 404

    @respx.mock
    def test_cancel_returns_none(self, sync_client):
        respx.delete(f"{BASE}/shipments/shp_TEST01").mock(
            return_value=httpx.Response(204)
        )
        result = sync_client.shipments.cancel("shp_TEST01")
        assert result is None

    @respx.mock
    def test_create_409_conflict_raises(self, sync_client):
        respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(
                409, json={"error": {"code": "DUPLICATE", "message": "Already exists"}}
            )
        )
        with pytest.raises(ConflictError):
            sync_client.shipments.create(_make_request())

    @respx.mock
    def test_create_422_validation_raises(self, sync_client):
        respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(
                422,
                json={
                    "error": {
                        "code": "MISSING_REQUIRED_FIELD",
                        "message": "tracking_number is required",
                        "field_errors": [{"field": "tracking_number", "message": "required"}],
                    }
                },
            )
        )
        with pytest.raises(ValidationError) as exc_info:
            sync_client.shipments.create(_make_request())
        assert exc_info.value.field_errors[0]["field"] == "tracking_number"

    @respx.mock
    def test_rate_limit_carries_retry_after(self, sync_client):
        # Exhaust retries immediately by setting max_retries=0
        http = httpx.Client(base_url=BASE)
        client = ShipmentClient(api_key=API_KEY, http_client=http, max_retries=0)
        respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(
                429,
                headers={"Retry-After": "30"},
                json={"error": {"code": "RATE_LIMIT", "message": "Too many requests"}},
            )
        )
        with pytest.raises(RateLimitError) as exc_info:
            client.shipments.create(_make_request())
        assert exc_info.value.retry_after == 30
        client.close()

    @respx.mock
    def test_api_key_in_every_request(self, sync_client):
        route = respx.get(f"{BASE}/shipments/shp_TEST01").mock(
            return_value=httpx.Response(200, json=_shipment_body())
        )
        sync_client.shipments.get("shp_TEST01")
        assert route.calls[0].request.headers["X-API-Key"] == API_KEY


# ── Batches — sync ─────────────────────────────────────────────────────────────

class TestBatchesSync:
    @respx.mock
    def test_create_returns_batch(self, sync_client):
        respx.post(f"{BASE}/shipments/bulk").mock(
            return_value=httpx.Response(
                202,
                json={
                    "batch_id": "bat_TEST01",
                    "status": "processing",
                    "submitted": 2,
                    "created_at": "2026-02-27T10:32:00Z",
                    "status_url": f"{BASE}/batches/bat_TEST01",
                },
            )
        )
        batch = sync_client.batches.create("acme", [_make_request(), _make_request()])
        assert batch.batch_id == "bat_TEST01"
        assert batch.status == BatchStatus.PROCESSING
        assert not batch.is_done

    @respx.mock
    def test_create_from_csv_sends_multipart(self, sync_client):
        route = respx.post(f"{BASE}/shipments/bulk").mock(
            return_value=httpx.Response(
                202,
                json={
                    "batch_id": "bat_CSV01",
                    "status": "queued",
                    "submitted": 1,
                    "created_at": "2026-02-27T10:32:00Z",
                    "status_url": f"{BASE}/batches/bat_CSV01",
                },
            )
        )
        sync_client.batches.create_from_csv("acme", [_make_request()])
        content_type = route.calls[0].request.headers["content-type"]
        assert "multipart/form-data" in content_type

    @respx.mock
    def test_get_batch_with_failures(self, sync_client):
        respx.get(f"{BASE}/batches/bat_TEST01").mock(
            return_value=httpx.Response(
                200,
                json={
                    "batch_id": "bat_TEST01",
                    "status": "completed_with_errors",
                    "submitted": 3,
                    "created_at": "2026-02-27T10:32:00Z",
                    "completed_at": "2026-02-27T10:33:00Z",
                    "status_url": f"{BASE}/batches/bat_TEST01",
                    "summary": {"total": 3, "succeeded": 2, "failed": 1},
                    "failures": [
                        {
                            "row": 2,
                            "tracking_number": "1Z000",
                            "error": {
                                "code": "INVALID_DESTINATION",
                                "message": "Unserviceable",
                                "retryable": False,
                            },
                        }
                    ],
                },
            )
        )
        batch = sync_client.batches.get("bat_TEST01")
        assert batch.is_done
        assert batch.has_failures
        assert len(batch.failures) == 1
        assert batch.failures[0].error.code == "INVALID_DESTINATION"
        assert not batch.failures[0].error.retryable

    @respx.mock
    def test_wait_polls_until_done(self, sync_client, monkeypatch):
        monkeypatch.setattr("time.sleep", lambda _: None)
        call_count = 0

        def batch_response(request, route):
            nonlocal call_count
            call_count += 1
            status = "processing" if call_count < 3 else "completed"
            return httpx.Response(
                200,
                json={
                    "batch_id": "bat_POLL",
                    "status": status,
                    "submitted": 1,
                    "created_at": "2026-02-27T10:32:00Z",
                    "status_url": f"{BASE}/batches/bat_POLL",
                    "summary": {"total": 1, "succeeded": 1, "failed": 0},
                },
            )

        respx.get(f"{BASE}/batches/bat_POLL").mock(side_effect=batch_response)
        batch = sync_client.batches.wait("bat_POLL", poll_interval=0.01)
        assert batch.status == BatchStatus.COMPLETED
        assert call_count == 3


# ── Webhooks — sync ────────────────────────────────────────────────────────────

class TestWebhooksSync:
    @respx.mock
    def test_create_webhook(self, sync_client):
        respx.post(f"{BASE}/partners/acme/webhooks").mock(
            return_value=httpx.Response(
                201,
                json={
                    "id": "wh_TEST01",
                    "partner_id": "acme",
                    "url": "https://partner.example.com/hooks",
                    "events": ["shipment.delivered", "shipment.failed"],
                    "created_at": "2026-02-27T10:32:00Z",
                },
            )
        )
        webhook = sync_client.webhooks.create(
            "acme",
            CreateWebhookRequest(
                url="https://partner.example.com/hooks",
                events=[WebhookEvent.SHIPMENT_DELIVERED, WebhookEvent.SHIPMENT_FAILED],
                secret="whsec_testsecret",
            ),
        )
        assert webhook.id == "wh_TEST01"
        assert WebhookEvent.SHIPMENT_DELIVERED in webhook.events

    @respx.mock
    def test_list_webhooks(self, sync_client):
        respx.get(f"{BASE}/partners/acme/webhooks").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "wh_A",
                            "partner_id": "acme",
                            "url": "https://a.example.com",
                            "events": ["shipment.received"],
                            "created_at": "2026-02-27T10:00:00Z",
                        },
                        {
                            "id": "wh_B",
                            "partner_id": "acme",
                            "url": "https://b.example.com",
                            "events": ["shipment.delivered"],
                            "created_at": "2026-02-27T11:00:00Z",
                        },
                    ],
                    "total": 2,
                },
            )
        )
        webhooks = sync_client.webhooks.list("acme")
        assert len(webhooks) == 2
        assert webhooks[0].id == "wh_A"

    @respx.mock
    def test_delete_webhook(self, sync_client):
        respx.delete(f"{BASE}/partners/acme/webhooks/wh_TEST01").mock(
            return_value=httpx.Response(204)
        )
        result = sync_client.webhooks.delete("acme", "wh_TEST01")
        assert result is None


# ── Webhook verification ───────────────────────────────────────────────────────

class TestWebhookVerifier:
    SECRET = "whsec_testsecret"

    def _sign(self, payload: bytes) -> str:
        digest = hmac.new(self.SECRET.encode(), payload, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    def test_valid_signature_returns_delivery(self):
        payload = json.dumps(
            {
                "event": "shipment.delivered",
                "shipment_id": "shp_TEST01",
                "current_status": "delivered",
                "occurred_at": "2026-02-27T14:00:00Z",
            }
        ).encode()
        verifier = WebhookVerifier(self.SECRET)
        delivery = verifier.verify(payload, self._sign(payload))
        assert delivery.event == WebhookEvent.SHIPMENT_DELIVERED
        assert delivery.shipment_id == "shp_TEST01"

    def test_tampered_payload_raises(self):
        payload = b'{"event": "shipment.delivered", "occurred_at": "2026-02-27T14:00:00Z"}'
        verifier = WebhookVerifier(self.SECRET)
        with pytest.raises(WebhookSignatureError):
            verifier.verify(payload, "sha256=badhash000")

    def test_missing_scheme_prefix_raises(self):
        verifier = WebhookVerifier(self.SECRET)
        with pytest.raises(WebhookSignatureError, match="must start with"):
            verifier.verify(b"payload", "badhash")

    def test_sign_roundtrip(self):
        verifier = WebhookVerifier(self.SECRET)
        payload = b'{"event": "shipment.received", "shipment_id": "x", "occurred_at": "2026-02-27T10:00:00Z"}'
        header = verifier.sign(payload)
        delivery = verifier.verify(payload, header)
        assert delivery.event == WebhookEvent.SHIPMENT_RECEIVED

    def test_string_payload_accepted(self):
        verifier = WebhookVerifier(self.SECRET)
        payload_str = '{"event": "shipment.failed", "shipment_id": "y", "occurred_at": "2026-02-27T10:00:00Z"}'
        header = verifier.sign(payload_str.encode())
        delivery = verifier.verify(payload_str, header)
        assert delivery.event == WebhookEvent.SHIPMENT_FAILED


# ── Async client ───────────────────────────────────────────────────────────────

class TestShipmentsAsync:
    @respx.mock
    @pytest.mark.asyncio
    async def test_create_async(self, async_client):
        respx.post(f"{BASE}/shipments").mock(
            return_value=httpx.Response(201, json=_shipment_body())
        )
        async with async_client:
            shipment = await async_client.shipments.create(_make_request())
        assert shipment.id == "shp_TEST01"
        assert shipment.status == ShipmentStatus.RECEIVED

    @respx.mock
    @pytest.mark.asyncio
    async def test_get_async(self, async_client):
        respx.get(f"{BASE}/shipments/shp_TEST01").mock(
            return_value=httpx.Response(200, json=_shipment_body("delivered"))
        )
        async with async_client:
            shipment = await async_client.shipments.get("shp_TEST01")
        assert shipment.status == ShipmentStatus.DELIVERED
        assert shipment.status.is_terminal

    @respx.mock
    @pytest.mark.asyncio
    async def test_batch_create_async(self, async_client):
        respx.post(f"{BASE}/shipments/bulk").mock(
            return_value=httpx.Response(
                202,
                json={
                    "batch_id": "bat_ASYNC01",
                    "status": "queued",
                    "submitted": 1,
                    "created_at": "2026-02-27T10:32:00Z",
                    "status_url": f"{BASE}/batches/bat_ASYNC01",
                },
            )
        )
        async with async_client:
            batch = await async_client.batches.create("acme", [_make_request()])
        assert batch.batch_id == "bat_ASYNC01"


# ── Model unit tests ───────────────────────────────────────────────────────────

class TestModels:
    def test_shipment_status_terminal(self):
        assert ShipmentStatus.DELIVERED.is_terminal
        assert ShipmentStatus.FAILED.is_terminal
        assert ShipmentStatus.CANCELLED.is_terminal
        assert not ShipmentStatus.IN_TRANSIT.is_terminal
        assert not ShipmentStatus.RECEIVED.is_terminal

    def test_batch_to_csv_round_trip(self):
        requests = [_make_request()]
        csv_bytes = CreateShipmentRequest.batch_to_csv(requests)
        assert b"tracking_number" in csv_bytes
        assert b"1Z999AA10123456784" in csv_bytes
        assert b"LAX-01" in csv_bytes

    def test_batch_to_csv_empty_raises(self):
        with pytest.raises(ValueError, match="must not be empty"):
            CreateShipmentRequest.batch_to_csv([])

    def test_origin_to_dict(self):
        origin = Origin(facility="LAX-01", country="US")
        assert origin.to_dict() == {"facility": "LAX-01", "country": "US"}

    def test_destination_optional_fields(self):
        dest = Destination(country="US")
        d = dest.to_dict()
        assert "postal_code" not in d
        assert d["country"] == "US"

    def test_shipment_from_dict_full(self):
        shipment = Shipment.from_dict(_shipment_body("in_transit"))
        assert shipment.status == ShipmentStatus.IN_TRANSIT
        assert shipment.links is not None
        assert "shp_TEST01" in shipment.links.self_url
        assert len(shipment.timeline) == 1
