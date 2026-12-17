"""
FingerPay - OTP Repository (Supabase-backed)
Stores short-lived OTP codes for customer mobile/email verification.
"""
from datetime import datetime, timedelta, timezone

from config.settings import OTP_EXPIRY_MINUTES
from database.supabase_client import get_client


def store_otp(mobile: str, email: str, otp: str) -> None:
    client = get_client()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRY_MINUTES)
    ).isoformat()
    # Clear any previous unused OTP for this mobile before storing the new one
    client.table("otp_codes").delete().eq("mobile", mobile).execute()
    client.table("otp_codes").insert(
        {"mobile": mobile, "email": email, "otp": otp, "expires_at": expires_at}
    ).execute()


def verify_otp(mobile: str, entered_otp: str) -> bool:
    client = get_client()
    result = (
        client.table("otp_codes")
        .select("otp, expires_at")
        .eq("mobile", mobile)
        .limit(1)
        .execute()
    )
    if not result.data:
        return False
    row = result.data[0]
    expires_at = datetime.fromisoformat(row["expires_at"])
    if datetime.now(timezone.utc) > expires_at:
        return False
    if row["otp"] != entered_otp:
        return False
    client.table("otp_codes").delete().eq("mobile", mobile).execute()
    return True
