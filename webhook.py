"""
Webhook signature verification utility.

Partners receiving deliveries should call ``WebhookVerifier.verify()``
before trusting the payload::

    verifier = WebhookVerifier(secret="whsec_...")
    delivery = verifier.verify(
        payload=request.body,
        signature_header=request.headers["X-Signature-256"],
    )
    # delivery is a WebhookDelivery — only reached if signature is valid
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from ._exceptions import WebhookSignatureError
from .models.webhook import WebhookDelivery


class WebhookVerifier:
    """
    Verifies HMAC-SHA256 signatures on incoming webhook deliveries.

    Parameters
    ----------
    secret:
        The plaintext secret you provided when registering the webhook.
        Keep this in an environment variable, not in source code.
    """

    _SCHEME = "sha256="

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        self._secret = secret.encode()

    def verify(
        self,
        payload: bytes | str,
        signature_header: str,
    ) -> WebhookDelivery:
        """
        Verify *signature_header* against *payload* and return a parsed
        :class:`WebhookDelivery` if authentic.

        Parameters
        ----------
        payload:
            Raw request body bytes (do **not** decode before passing).
        signature_header:
            Value of the ``X-Signature-256`` HTTP header, e.g.
            ``"sha256=abcdef1234..."``.

        Raises
        ------
        WebhookSignatureError
            If the signature is missing, malformed, or does not match.
        """
        if isinstance(payload, str):
            payload = payload.encode()

        if not signature_header.startswith(self._SCHEME):
            raise WebhookSignatureError(
                f"X-Signature-256 must start with '{self._SCHEME}'"
            )

        expected_hex = signature_header[len(self._SCHEME):]
        computed = hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

        # Constant-time comparison to prevent timing attacks
        if not hmac.compare_digest(computed, expected_hex):
            raise WebhookSignatureError(
                "Webhook signature mismatch — payload may have been tampered with"
            )

        try:
            data: dict[str, Any] = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise WebhookSignatureError(
                f"Signature is valid but payload is not JSON: {exc}"
            ) from exc

        return WebhookDelivery.from_dict(data)

    def sign(self, payload: bytes | str) -> str:
        """
        Compute the ``X-Signature-256`` header value for *payload*.

        Useful for testing your webhook endpoint locally::

            verifier = WebhookVerifier(secret="whsec_test")
            header = verifier.sign(b'{"event": "shipment.delivered", ...}')
        """
        if isinstance(payload, str):
            payload = payload.encode()
        digest = hmac.new(self._secret, payload, hashlib.sha256).hexdigest()
        return f"{self._SCHEME}{digest}"
