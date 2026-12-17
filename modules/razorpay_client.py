"""
FingerPay – Razorpay Client
============================
Thin wrapper around the Razorpay Python SDK.

Environment variables (set in .env):
    RAZORPAY_KEY_ID      – Your Razorpay Key ID  (rzp_test_… or rzp_live_…)
    RAZORPAY_KEY_SECRET  – Your Razorpay Key Secret

Usage:
    from modules.razorpay_client import RazorpayClient
    rz = RazorpayClient()
    order = rz.create_order(amount=850.0, receipt_id="INV-12345")
    ok    = rz.verify_signature(order["id"], payment_id, signature)
"""

import os
import hmac
import hashlib
import logging
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger("fingerpay.razorpay")


class RazorpayClient:
    """Thread-safe Razorpay helper (one instance per session)."""

    def __init__(self):
        self._key_id     = os.getenv("RAZORPAY_KEY_ID", "")
        self._key_secret = os.getenv("RAZORPAY_KEY_SECRET", "")

        if not self._key_id or not self._key_secret:
            log.warning(
                "RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET not set. "
                "Using demo mock mode — no real payments will occur."
            )
            self._client = None
        else:
            import razorpay
            self._client = razorpay.Client(
                auth=(self._key_id, self._key_secret)
            )
            log.info("Razorpay client initialised (key: %s…)", self._key_id[:16])

    # ── Public helpers ────────────────────────────────────────────────────────

    def create_order(
        self,
        amount: float,
        receipt_id: str,
        notes: dict | None = None,
    ) -> dict:
        """
        Create a Razorpay order.

        Parameters
        ----------
        amount     : Total amount in INR (converted to paise internally).
        receipt_id : Unique invoice / receipt number string.
        notes      : Optional key-value pairs attached to the order.

        Returns
        -------
        Razorpay order dict with at least ``id``, ``amount``, ``currency``.
        Falls back to a mock order if the SDK is unavailable.
        """
        payload: dict = {
            "amount":          int(amount * 100),   # paise
            "currency":        "INR",
            "receipt":         receipt_id,
            "payment_capture": 1,
        }
        if notes:
            payload["notes"] = notes

        if self._client is None:
            log.warning("Mock mode: returning fake Razorpay order.")
            return self._mock_order(payload)

        try:
            order = self._client.order.create(data=payload)
            log.info(
                "Order created: id=%s  amount=₹%.2f  receipt=%s",
                order["id"], amount, receipt_id,
            )
            return order
        except Exception as exc:
            log.error("Razorpay create_order failed: %s — using mock.", exc)
            return self._mock_order(payload)

    def verify_signature(
        self,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> bool:
        """
        Verify Razorpay HMAC-SHA256 payment signature.

        Returns True if the signature is valid (payment is authentic).
        In mock mode always returns True.
        """
        if self._client is None:
            log.warning("Mock mode: skipping signature verification → True.")
            return True

        try:
            message   = f"{order_id}|{payment_id}".encode()
            secret    = self._key_secret.encode()
            expected  = hmac.new(secret, message, hashlib.sha256).hexdigest()
            valid     = hmac.compare_digest(expected, signature)
            if valid:
                log.info("Signature verified ✅  payment_id=%s", payment_id)
            else:
                log.warning("Signature mismatch ❌  payment_id=%s", payment_id)
            return valid
        except Exception as exc:
            log.error("Signature verification error: %s", exc)
            return False

    @property
    def key_id(self) -> str:
        """Public key used to initialise Razorpay JS checkout."""
        return self._key_id

    # ── Private ───────────────────────────────────────────────────────────────

    @staticmethod
    def _mock_order(payload: dict) -> dict:
        return {
            "id":       f"mock_order_{payload['receipt']}",
            "amount":   payload["amount"],
            "currency": payload["currency"],
            "receipt":  payload["receipt"],
            "status":   "created",
        }
