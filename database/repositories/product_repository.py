"""
FingerPay - Product Repository (Supabase-backed)
"""
from database.supabase_client import get_client


def get_all_products() -> list:
    client = get_client()
    result = client.table("products").select("*").order("name").execute()
    return result.data


def add_product(barcode: str, name: str, price: float, gst: float) -> bool:
    client = get_client()
    existing = client.table("products").select("barcode").eq("barcode", barcode).execute()
    if existing.data:
        return False
    client.table("products").insert(
        {"barcode": barcode, "name": name, "price": price, "gst": gst}
    ).execute()
    return True


def update_product(barcode: str, **fields) -> bool:
    client = get_client()
    client.table("products").update(fields).eq("barcode", barcode).execute()
    return True


def delete_product(barcode: str) -> bool:
    client = get_client()
    client.table("products").delete().eq("barcode", barcode).execute()
    return True
