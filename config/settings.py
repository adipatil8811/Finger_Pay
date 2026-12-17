"""
FingerPay - Application Settings
Typed, validated configuration loaded from environment variables.
Fails fast (at import time) if a required value is missing, instead of
surfacing a confusing error deep inside a UI click handler later.

Added in v2.0:
  - RazorpayConfig  — key/secret for payment/top-up flows
  - MERCHANT_ID     — default merchant receiving fingerprint payments
  - FP_RATE_LIMIT_* — fingerprint attempt lockout settings
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise RuntimeError(
            f"Missing required environment variable: {key}. "
            f"Copy .env.example to .env and fill in real values."
        )
    return value


@dataclass(frozen=True)
class SupabaseConfig:
    url: str
    anon_key: str


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    user: str
    password: str


@dataclass(frozen=True)
class RazorpayConfig:
    key_id: str
    key_secret: str


SUPABASE = SupabaseConfig(
    url=_require("SUPABASE_URL"),
    anon_key=_require("SUPABASE_ANON_KEY"),
)

SMTP = SMTPConfig(
    host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
    port=int(os.getenv("SMTP_PORT", "587")),
    user=_require("SMTP_USER"),
    password=_require("SMTP_PASS"),
)

OTP_EXPIRY_MINUTES  = int(os.getenv("OTP_EXPIRY_MINUTES",  "10"))
SERIAL_DEFAULT_PORT = os.getenv("SERIAL_DEFAULT_PORT", "COM5")
DEFAULT_SERIAL_PORT = SERIAL_DEFAULT_PORT
SERIAL_DEFAULT_BAUD = int(os.getenv("SERIAL_DEFAULT_BAUD", "115200"))


# ── Razorpay ──────────────────────────────────────────────────────────────────
# Reads from .env — falls back to empty strings (mock mode) if not set.
RAZORPAY = RazorpayConfig(
    key_id     = os.getenv("RAZORPAY_KEY_ID",     ""),
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", ""),
)

# ── Wallet / Merchant ─────────────────────────────────────────────────────────
# Default merchant ID that receives fingerprint payments at the POS terminal.
MERCHANT_ID = int(os.getenv("MERCHANT_ID", "1"))

# ── Fingerprint rate limiting ─────────────────────────────────────────────────
# After FP_RATE_LIMIT_MAX consecutive failures the customer is locked out
# for FP_LOCKOUT_MINUTES minutes. Reset on any successful scan.
FP_RATE_LIMIT_MAX    = int(os.getenv("FP_RATE_LIMIT_MAX",   "5"))
FP_LOCKOUT_MINUTES   = int(os.getenv("FP_LOCKOUT_MINUTES",  "15"))

# ── Flask API base URL (sidecar server) ───────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:5000")
