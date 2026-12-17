"""
FingerPay - Supabase Client Singleton
One client instance shared across the whole app instead of re-authenticating
per call. Repositories import get_client() rather than constructing their own.
"""
from typing import Optional

from supabase import Client, create_client

from config.settings import SUPABASE

_client: Optional[Client] = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = create_client(SUPABASE.url, SUPABASE.anon_key)
    return _client
