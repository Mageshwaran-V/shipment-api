"""
shipment_sdk — Python client for the Shipment Integration API
=============================================================

Quick start::

    from shipment_sdk import ShipmentClient
    from shipment_sdk.models import (
        CreateShipmentRequest, Destination, Origin, ShipmentItem,
    )

    client = ShipmentClient(api_key="sk_live_...")
    shipment = client.shipments.create(
        CreateShipmentRequest(
            partner_id="acme-logistics",
            tracking_number="1Z999AA10123456784",
            origin=Origin(facility="LAX-01", country="US"),
            destination=Destination(postal_code="10001", country="US"),
            items=[ShipmentItem(sku="WIDGET-42", quantity=3, weight_kg=1.2)],
        )
    )

Async::

    from shipment_sdk import AsyncShipmentClient
    async with AsyncShipmentClient(api_key="...") as client:
        shipment = await client.shipments.create(request)

Webhooks::

    from shipment_sdk import WebhookVerifier
    verifier = WebhookVerifier(secret="whsec_...")
    delivery = verifier.verify(payload=body, signature_header=header)
"""
from ._client import AsyncShipmentClient, ShipmentClient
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
    SSEError,
    ValidationError,
    WebhookSignatureError,
)
from .webhook import WebhookVerifier

__all__ = [
    # Clients
    "ShipmentClient",
    "AsyncShipmentClient",
    # Webhook verification
    "WebhookVerifier",
    # Exceptions
    "ShipmentAPIError",
    "AuthenticationError",
    "PermissionError",
    "NotFoundError",
    "ConflictError",
    "ValidationError",
    "PayloadTooLargeError",
    "RateLimitError",
    "ServerError",
    "ConnectionError",
    "SSEError",
    "WebhookSignatureError",
]

__version__ = "1.0.0"
