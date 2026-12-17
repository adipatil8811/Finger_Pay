"""
FingerPay - Customer Repository (Supabase-backed with robust fallback)
"""
from database.supabase_client import get_client


def get_all_customers() -> list:
    customers = []
    try:
        client = get_client()
        result = client.table("customers").select("*").order("id").execute()
        customers = result.data or []
    except Exception as e:
        print(f"[Supabase] get_all_customers error: {e}")
        from database.db import _customers
        customers = [dict(c) for c in _customers()]

    # If Supabase returned 0 but local DB has records, or to sync sequential IDs
    from database.db import _customers, get_customer_by_mobile, get_wallet
    local_custs = _customers()
    if not customers and local_custs:
        customers = [dict(c) for c in local_custs]

    # Sync fresh real-time attributes from local DB
    try:
        for c in customers:
            mob = c.get("mobile")
            local_c = get_customer_by_mobile(mob) if mob else None
            if local_c:
                c["id"] = local_c["id"]
                c["member_id"] = local_c.get("member_id", f"MBR-{local_c['id']:04d}")
                c["balance"] = float(local_c.get("balance", 0.0) or 0.0)
                c["account_number"] = local_c.get("account_number", c.get("account_number"))
            else:
                cid = c.get("id", 1)
                c.setdefault("member_id", f"MBR-{cid:04d}")
    except Exception as exc:
        print(f"[CustomerRepo] Sync notice: {exc}")

    return customers


def register_customer(name: str, mobile: str, email: str, bank_code: str = "जनहित पतसंस्था मर्या. येरमाळा", account_number: str = "", balance: float = 2000.0) -> bool:
    success = False
    from database.db import register_customer as register_local, _customers
    cid = max((c.get("id", 0) for c in _customers()), default=0) + 1
    acc_no = account_number or f"JGB-SAV-{102400 + cid}"
    mem_id = f"MBR-{cid:04d}"

    try:
        client = get_client()
        existing = client.table("customers").select("id").eq("mobile", mobile).execute()
        if not existing.data:
            insert_payload = {
                "name": name,
                "mobile": mobile,
                "email": email,
                "bank_name": bank_code,
                "account_number": acc_no,
                "balance": balance,
            }
            client.table("customers").insert(insert_payload).execute()
        success = True
    except Exception as e:
        print(f"[Supabase] register_customer error: {e}")

    try:
        register_local(name, mobile, email, bank_code, acc_no)
        success = True
    except Exception as e:
        print(f"[Local DB] register_customer error: {e}")

    return success




def delete_customer(customer_id: int) -> None:
    try:
        client = get_client()
        client.table("customers").delete().eq("id", customer_id).execute()
    except Exception as e:
        msg = str(e)
        if "foreign key constraint" in msg and "transactions" in msg:
            raise Exception("Cannot delete this customer because they have existing transactions.\nAccount must be preserved for audit history.")
        print(f"[Supabase] delete_customer error: {e}")
        raise Exception(msg)


import hashlib
import base64
from cryptography.fernet import Fernet

# Derive same key as local db for simplicity if fallback happens
_STATIC_KEY = base64.urlsafe_b64encode(hashlib.sha256(b"fingerpay_secret_key_32_bytes_!!").digest())
_cipher = Fernet(_STATIC_KEY)

def save_fingerprint_template(mobile: str, template_hex: str, sensor_slot_id: int = None, finger_type: str = "RIGHT_THUMB") -> bool:
    """Save 512-byte hex fingerprint template to fingerprint_templates table / local DB."""
    if not template_hex or len(template_hex) < 64:
        raise Exception("Fingerprint template invalid")
        
    try:
        raw_bytes = bytes.fromhex(template_hex.strip())
        template_hash = hashlib.sha256(raw_bytes).hexdigest()
    except Exception:
        raise Exception("Template hash generation failed")

    # ── Biometric Duplicate Check ──
    from modules.fingerprint_service import check_enrollment_duplicate
    from database.db import DuplicateFingerprintError
    dup_status, matched_info = check_enrollment_duplicate(template_hex, mobile)
    if dup_status == "DIFFERENT_MEMBER":
        raise DuplicateFingerprintError("Fingerprint already registered to another member", matched_info)

    # 1. Update Supabase
    supabase_cid = None
    try:
        client = get_client()
        cust = client.table("customers").select("id").eq("mobile", str(mobile).strip()).execute()
        if cust.data and len(cust.data) > 0:
            supabase_cid = cust.data[0]["id"]
            encrypted_data = _cipher.encrypt(template_hex.encode()).decode()
            
            try:
                client.table("fingerprint_templates").upsert({
                    "customer_id": supabase_cid,
                    "member_id": f"MBR-{int(supabase_cid):04d}",
                    "finger_type": finger_type,
                    "scanner_slot": sensor_slot_id or 1,
                    "scanner_template_id": sensor_slot_id or 1,
                    "sensor_slot_id": sensor_slot_id or 1,
                    "encrypted_template": encrypted_data,
                    "template_hash": template_hash,
                    "active": True
                }).execute()
            except Exception as insert_err:
                print(f"[Supabase] fingerprint_templates insert notice: {insert_err}")
            
            # Always update sensor_slot_id and template in Supabase customers table
            update_data = {
                "fingerprint_template": template_hex,
                "template_hash": template_hash,
                "fingerprint_registered": True
            }
            if sensor_slot_id is not None:
                update_data["sensor_slot_id"] = sensor_slot_id
                update_data["scanner_slot"] = sensor_slot_id
            try:
                client.table("customers").update(update_data).eq("id", supabase_cid).execute()
            except Exception:
                pass
    except Exception as exc:
        print(f"[Supabase] save_fingerprint_template notice: {exc}")
    
    # 2. Always save to Local DB
    from database.db import save_fingerprint_template as save_local, get_customer_by_mobile, register_customer as register_local
    local_c = get_customer_by_mobile(mobile)
    if not local_c:
        # Auto-create local record if registered in Supabase
        register_local(name=f"Member", mobile=str(mobile).strip(), email="", bank="जनहित पतसंस्था मर्या. येरमाळा")
    
    res = save_local(mobile, template_hex, sensor_slot_id or 1, finger_type)


    all_cur = get_all_fingerprint_templates()
    fp_count = sum(1 for t in all_cur if (t.get("mobile") == str(mobile).strip()) or (supabase_cid and t.get("customer_id") == supabase_cid))
    status_str = "REGISTERED" if fp_count > 0 else "INCOMPLETE"
    print(f"Member Mobile: {mobile}")
    print(f"Finger: {finger_type}")
    print(f"Template Saved: YES")
    print(f"Fingerprint Count: {fp_count}")
    print(f"Status: {status_str}")
    return res

def delete_fingerprint_template(mobile: str, finger_type: str) -> bool:
    cid = None
    try:
        from database.db import delete_fingerprint_template as delete_local, get_customer_by_mobile
        c = get_customer_by_mobile(mobile)
        if c:
            cid = c.get("id")
        delete_local(mobile, finger_type)
    except Exception:
        pass

    try:
        client = get_client()
        cust = client.table("customers").select("id").eq("mobile", mobile).execute()
        if cust.data:
            cid = cust.data[0]["id"]
            client.table("fingerprint_templates").delete().eq("customer_id", cid).eq("finger_type", finger_type).execute()
    except Exception as e:
        print(f"[Supabase] delete_fingerprint_template error: {e}")

    return True


def get_all_fingerprint_templates() -> list:
    """Fetch all active fingerprint templates from Supabase with fallback to local DB."""
    results = []
    seen_hashes = set()

    # 1. Fetch from Supabase
    try:
        client = get_client()
        resp = client.table("fingerprint_templates").select("*").execute()
        if resp.data:
            cust_resp = client.table("customers").select("id, mobile, name").execute()
            mob_map = {c["id"]: c.get("mobile", "") for c in (cust_resp.data or [])}
            name_map = {c["id"]: c.get("name", "सभासद") for c in (cust_resp.data or [])}
            for t in resp.data:
                if t.get("active") is False:
                    continue
                try:
                    enc = t.get("encrypted_template")
                    if enc:
                        decrypted = _cipher.decrypt(enc.encode()).decode()
                        thash = t.get("template_hash") or decrypted[:32]
                        seen_hashes.add(thash)
                        cid = t.get("customer_id")
                        results.append({
                            "fingerprint_id": t.get("id") or t.get("fingerprint_id"),
                            "customer_id": cid,
                            "name": name_map.get(cid, "सभासद"),
                            "member_id": f"MBR-{int(cid):04d}",
                            "mobile": mob_map.get(cid, ""),
                            "fingerprint_template": decrypted,
                            "finger_type": t.get("finger_type", "RIGHT_THUMB"),
                            "sensor_slot_id": t.get("sensor_slot_id", 1) or 1,
                            "active": t.get("active", True),
                            "template_hash": thash
                        })
                except Exception:
                    pass
    except Exception as e:
        print(f"[Supabase] get_all_fingerprint_templates notice: {e}")


    # 2. Merge / Fallback with local DB
    try:
        from database.db import get_all_fingerprint_templates as get_local
        local_templates = get_local()
        for lt in local_templates:
            thash = lt.get("template_hash") or (lt.get("fingerprint_template") or "")[:32]
            if thash and thash not in seen_hashes:
                results.append(lt)
                seen_hashes.add(thash)
    except Exception as e:
        print(f"[Local DB] get_all_fingerprint_templates error: {e}")

    return results


def reset_all_members_and_biometrics(serial_port: str = "COM5", clear_sensor: bool = True) -> dict:
    """Wipes all registered members, biometrics, and linked financial records."""
    from database.db import reset_all_members_and_biometrics as reset_db
    return reset_db(serial_port=serial_port, clear_sensor=clear_sensor)

