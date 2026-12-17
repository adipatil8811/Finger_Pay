"""
FingerPay - User Repository (Supabase-backed)
Mirrors the function signatures of the old database/db.py module so
login_screen.py and admin_panel.py need zero changes during migration.

Passwords are hashed with bcrypt. If you're migrating existing plaintext
passwords from SQLite, you'll need to re-hash them once during import
(there's no way to recover a hash from nothing, so old plaintext rows can
be hashed directly; you can't migrate FROM an existing bcrypt hash either,
so do this step before dropping the old database).
"""
from typing import Optional

import bcrypt

from database.supabase_client import get_client


def authenticate_user(username: str, password: str) -> Optional[dict]:
    client = get_client()
    result = (
        client.table("users")
        .select("id, username, password_hash, role")
        .eq("username", username)
        .limit(1)
        .execute()
    )
    rows = result.data
    if not rows:
        return None
    user = rows[0]
    if bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return {"id": user["id"], "username": user["username"], "role": user["role"]}
    return None


def get_all_users() -> list:
    client = get_client()
    result = client.table("users").select("id, username, role").order("id").execute()
    return result.data


def add_user(username: str, password: str, role: str) -> bool:
    client = get_client()
    existing = client.table("users").select("id").eq("username", username).execute()
    if existing.data:
        return False
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    client.table("users").insert(
        {"username": username, "password_hash": password_hash, "role": role}
    ).execute()
    return True


def delete_user(user_id: int) -> None:
    client = get_client()
    client.table("users").delete().eq("id", user_id).execute()
