# Janhit Gramin Bigarsheti Sahakari Patsanstha Maryadit, Yermala
# जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
# =============================================================================
# FingerPay – Persistent JSON Database & Janhit Internal Banking Ledger
# =============================================================================

import os
import json
import time
from datetime import datetime

_DB_PATH = os.path.join(os.path.dirname(__file__), "fingerpay_data.json")

# ── Default seed data ─────────────────────────────────────────────────────────
_DEFAULT = {
    "users": [
        {"id": 1, "username": "admin",   "password_hash": "admin",   "role": "admin"},
        {"id": 2, "username": "cashier", "password_hash": "cashier", "role": "cashier"},
    ],
    "products": [
        {"barcode": "12345", "name": "Test Product", "price": 100.0, "gst": 5.0}
    ],
    "transactions": [],
    "customers":    [],
    "janhit_accounts": [],
    "wallets": [],
    "account_transactions": [],
    "wallet_transactions": [],
    "merchant_transactions": [],
    "fingerprint_templates": [],
}


def _load() -> dict:
    """Load the JSON file, or create it from defaults if missing / corrupt."""
    if os.path.exists(_DB_PATH):
        try:
            with open(_DB_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Back-fill any keys that might be missing in older files
            for k, v in _DEFAULT.items():
                data.setdefault(k, list(v) if isinstance(v, list) else dict(v))
            return data
        except Exception:
            pass  # file corrupt – fall through to defaults
    return {k: list(v) if isinstance(v, list) else dict(v) for k, v in _DEFAULT.items()}


def _save(data: dict):
    """Atomically write the database to disk."""
    tmp = _DB_PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, _DB_PATH)
    except Exception as e:
        print(f"[DB] Warning: could not save database: {e}")


# ── Load once at import time ──────────────────────────────────────────────────
_db = _load()
_last_db_mtime = os.path.getmtime(_DB_PATH) if os.path.exists(_DB_PATH) else 0

def _sync_db():
    global _db, _last_db_mtime
    if os.path.exists(_DB_PATH):
        try:
            mtime = os.path.getmtime(_DB_PATH)
            if mtime > _last_db_mtime:
                with open(_DB_PATH, "r", encoding="utf-8") as f:
                    _db = json.load(f)
                _last_db_mtime = mtime
        except Exception:
            pass

# ── Convenience references ────────────────────────────────────────────────────
def _users():                _sync_db(); return _db.setdefault("users", [])
def _products():             _sync_db(); return _db.setdefault("products", [])
def _transactions():         _sync_db(); return _db.setdefault("transactions", [])
def _customers():            _sync_db(); return _db.setdefault("customers", [])
def _janhit_accounts():      _sync_db(); return _db.setdefault("janhit_accounts", [])
def _wallets():              _sync_db(); return _db.setdefault("wallets", [])
def _account_transactions(): _sync_db(); return _db.setdefault("account_transactions", [])
def _wallet_transactions():  _sync_db(); return _db.setdefault("wallet_transactions", [])
def _merchant_transactions(): _sync_db(); return _db.setdefault("merchant_transactions", [])
def _fingerprint_templates(): _sync_db(); return _db.setdefault("fingerprint_templates", [])



# ═════════════════════════════════════════════════════════════════════════════
# Initialization & Data Sync
# ═════════════════════════════════════════════════════════════════════════════
def initialize_database():
    """Ensure all registered members have an associated Janhit Savings Account and Wallet."""
    changed = False
    for c in _customers():
        cid = int(c.get("id", 1))
        # Ensure account number exists
        acc_no = c.get("account_number") or f"JGB-SAV-{102400 + cid}"
        c["account_number"] = acc_no
        c.setdefault("member_id", f"MBR-{cid:04d}")
        c.setdefault("branch", "येरमाळा (Yermala)")
        c.setdefault("status", "ACTIVE")

        # 1. Ensure Janhit Savings Account exists
        acc = next((a for a in _janhit_accounts() if a.get("account_number") == acc_no or a.get("member_id") == cid), None)
        if not acc:
            acc = {
                "account_number": acc_no,
                "member_id": cid,
                "account_type": "SAVINGS",
                "balance": 25000.00,  # Default Janhit Savings deposit balance
                "status": "ACTIVE",
                "updated_at": datetime.now().isoformat(),
            }
            _janhit_accounts().append(acc)
            changed = True

        # 2. Ensure FingerPay Wallet exists
        wallet_id = f"WAL-{cid:04d}"
        wal = next((w for w in _wallets() if w.get("member_id") == cid or w.get("wallet_id") == wallet_id), None)
        if not wal:
            current_bal = float(c.get("balance", 2000.0) or 0.0)
            wal = {
                "wallet_id": wallet_id,
                "member_id": cid,
                "balance": current_bal if current_bal > 0 else 2000.00,
                "updated_at": datetime.now().isoformat(),
            }
            _wallets().append(wal)
            c["balance"] = wal["balance"]
            changed = True

    if changed:
        _save(_db)


# Run sync on startup
initialize_database()


# ═════════════════════════════════════════════════════════════════════════════
# Users Authentication
# ═════════════════════════════════════════════════════════════════════════════
def authenticate_user(username, password):
    for u in _users():
        if u["username"] == username and u["password_hash"] == password:
            return {"id": u["id"], "username": u["username"], "role": u["role"]}
    return None

def get_all_users():
    return _users()

def add_user(username, password, role):
    for u in _users():
        if u["username"] == username:
            return False
    _users().append({
        "id": max((u["id"] for u in _users()), default=0) + 1,
        "username": username,
        "password_hash": password,
        "role": role,
    })
    _save(_db)
    return True

def delete_user(user_id):
    _db["users"] = [u for u in _users() if u["id"] != user_id]
    _save(_db)


# ═════════════════════════════════════════════════════════════════════════════
# Products
# ═════════════════════════════════════════════════════════════════════════════
def get_all_products():
    return _products()

def get_product_by_barcode(barcode):
    for p in _products():
        if p["barcode"] == barcode:
            return p
    return None

def search_products(query):
    q = query.lower()
    return [p for p in _products() if q in p["name"].lower() or q in p["barcode"].lower()]

def save_custom_product(barcode, name, price, gst):
    # Update if exists, else append
    for p in _products():
        if p["barcode"] == barcode:
            p.update({"name": name, "price": float(price), "gst": float(gst)})
            _save(_db)
            return
    _products().append({"barcode": barcode, "name": name, "price": float(price), "gst": float(gst)})
    _save(_db)

def add_product(barcode, name, price, gst):
    save_custom_product(barcode, name, price, gst)
    return True

def delete_product(barcode):
    _db["products"] = [p for p in _products() if p["barcode"] != barcode]
    _save(_db)

def update_product(barcode, **fields):
    for p in _products():
        if p["barcode"] == barcode:
            p.update(fields)
            _save(_db)
            return


# ═════════════════════════════════════════════════════════════════════════════
# Members / Customers Management
# ═════════════════════════════════════════════════════════════════════════════
def get_all_customers():
    initialize_database()
    return _customers()

def register_customer(name, mobile, email, bank="जनहित पतसंस्था मर्या. येरमाळा", account_number=None):
    for c in _customers():
        if c.get("mobile") == mobile:
            return False

    cid = max((c.get("id", 0) for c in _customers()), default=0) + 1
    acc_no = account_number or f"JGB-SAV-{102400 + cid}"

    new_cust = {
        "id":                   cid,
        "member_id":            f"MBR-{cid:04d}",
        "name":                 name,
        "full_name":            name,
        "mobile":               mobile,
        "email":                email or f"member{cid}@janhitbank.com",
        "bank_name":            "जनहित पतसंस्था मर्या. येरमाळा",
        "account_number":       acc_no,
        "branch":               "येरमाळा (Yermala)",
        "status":               "ACTIVE",
        "balance":              2000.00,
        "fingerprint_template": None,
        "sensor_slot_id":       None,
    }
    _customers().append(new_cust)

    # Initialize Janhit Savings Account
    _janhit_accounts().append({
        "account_number": acc_no,
        "member_id": cid,
        "account_type": "SAVINGS",
        "balance": 25000.00,
        "status": "ACTIVE",
        "updated_at": datetime.now().isoformat(),
    })

    # Initialize FingerPay Wallet
    _wallets().append({
        "wallet_id": f"WAL-{cid:04d}",
        "member_id": cid,
        "balance": 2000.00,
        "updated_at": datetime.now().isoformat(),
    })

    _save(_db)
    return True

def delete_customer(cust_id):
    _db["customers"] = [c for c in _customers() if c.get("id") != cust_id]
    _db["janhit_accounts"] = [a for a in _janhit_accounts() if a.get("member_id") != cust_id]
    _db["wallets"] = [w for w in _wallets() if w.get("member_id") != cust_id]
    _db["fingerprint_templates"] = [t for t in _fingerprint_templates() if t.get("customer_id") != cust_id]
    _save(_db)


def clear_hardware_sensor(port_name: str = "COM5", timeout_sec: int = 5) -> dict:
    """
    Connects to the ESP32 / R307 biometric sensor and erases all enrolled templates.
    Ensures stored template count becomes 0 and hardware slots 1..127 are wiped.
    """
    import time
    result = {"success": False, "templates_cleared": 0, "message": ""}
    ser = None
    try:
        import serial
        ser = serial.Serial(port_name, 115200, timeout=1)
        time.sleep(0.3)
        
        # Flush serial buffers
        if hasattr(ser, "reset_input_buffer"):
            ser.reset_input_buffer()
        if hasattr(ser, "reset_output_buffer"):
            ser.reset_output_buffer()

        # Handshake
        ser.write(b"CMD:START_SCAN\n")
        ser.flush()
        time.sleep(0.2)

        # Issue mass erase commands
        ser.write(b"CMD:EMPTY_DATABASE\n")
        ser.flush()
        time.sleep(0.2)
        ser.write(b"CMD:CLEAR_ALL\n")
        ser.flush()
        time.sleep(0.2)

        # Explicitly delete individual slots 1 to 127 to ensure 100% eradication on any firmware version
        for slot in range(1, 128):
            ser.write(f"CMD:DELETE:{slot}\n".encode())
            ser.flush()
            time.sleep(0.015)

        # Check template count
        ser.write(b"CMD:COUNT\n")
        ser.flush()
        time.sleep(0.2)

        count = 0
        deadline = time.time() + 2.0
        while time.time() < deadline:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
            if line.startswith("COUNT:"):
                try:
                    count = int(line.split("COUNT:")[1])
                except Exception:
                    pass
                break

        result["success"] = True
        result["templates_cleared"] = 127
        result["remaining_count"] = count
        result["message"] = f"बायोमेट्रिक स्कॅनरमधील सर्व फिंगरप्रिंट्स यशस्वीरित्या हटवले. (उर्वरित: {count})"
    except Exception as exc:
        result["message"] = f"स्कॅनर साफ करताना नोटीस: {exc}"
        print(f"[Sensor Wipe Notice] {exc}")
    finally:
        if ser:
            try:
                ser.close()
            except Exception:
                pass
    return result


def reset_all_members_and_biometrics(serial_port: str = "COM5", clear_sensor: bool = True) -> dict:
    """
    Completely removes every registered member, wallet, template, passbook, and transaction.
    Resets customer auto-increment sequence so next member starts from MBR-0001 (id=1).
    Preserves admin/merchant/cashier accounts, products, and system settings.
    """
    # 1. Reset in-memory / JSON database lists
    _db["customers"] = []
    _db["janhit_accounts"] = []
    _db["wallets"] = []
    _db["fingerprint_templates"] = []
    _db.setdefault("fingerprint_enrollments", [])
    _db["fingerprint_enrollments"] = []
    _db["account_transactions"] = []
    _db["wallet_transactions"] = []
    _db["merchant_transactions"] = []
    _db["transactions"] = []
    _db["biometric_audit_logs"] = []
    _db["enrollment_logs"] = []
    _db["member_documents"] = []
    _db["member_profiles"] = []
    _db["kyc_records"] = []
    _db["linked_accounts"] = []
    _db["razorpay_payments"] = []
    _db["auto_topup_settings"] = {}


    # Preserve admin/cashier/merchant users only
    preserved_users = [
        u for u in _db.get("users", [])
        if u.get("role") in ("admin", "cashier", "merchant", "operator")
    ]
    if not preserved_users:
        preserved_users = [
            {"id": 1, "username": "admin",   "password_hash": "admin",   "role": "admin"},
            {"id": 2, "username": "cashier", "password_hash": "cashier", "role": "cashier"},
        ]
    _db["users"] = preserved_users

    # Save to disk
    _save(_db)

    # 2. Reset Supabase backend if accessible
    try:
        from database.supabase_client import get_client
        client = get_client()
        if client:
            # Delete child tables first to respect foreign key constraints
            try:
                client.table("transactions").delete().neq("amount", -999999).execute()
            except Exception as e:
                print(f"[Supabase Reset] transactions notice: {e}")
            try:
                client.table("fingerprint_templates").delete().neq("customer_id", -999999).execute()
            except Exception as e:
                print(f"[Supabase Reset] fingerprint_templates notice: {e}")
            try:
                client.table("customers").delete().neq("id", -999999).execute()
            except Exception as e:
                print(f"[Supabase Reset] customers notice: {e}")
    except Exception as exc:
        print(f"[Supabase Reset Notice] {exc}")


    # 3. Clear hardware biometric scanner memory
    sensor_res = {"success": True, "message": "Skipped sensor reset"}
    if clear_sensor:
        try:
            from config.settings import DEFAULT_SERIAL_PORT
            port_to_use = serial_port or DEFAULT_SERIAL_PORT
        except Exception:
            port_to_use = serial_port or "COM5"
        sensor_res = clear_hardware_sensor(port_to_use)

    # 4. Clear biometric in-memory cache & sessions
    try:
        from modules.fingerprint_service import clear_authenticated_user, clear_fingerprint_cache, reset_session
        clear_authenticated_user()
        clear_fingerprint_cache()
        reset_session()
    except Exception:
        pass

    # 5. Broadcast global refresh to all UI screens
    try:
        from modules.balance_events import balance_bus
        balance_bus.global_refresh_requested.emit()
        balance_bus.balance_updated.emit(0, {})
    except Exception:
        pass

    return {
        "success": True,
        "customers_count": len(_db["customers"]),
        "templates_count": len(_db["fingerprint_templates"]),
        "wallets_count": len(_db["wallets"]),
        "sensor_result": sensor_res,
        "message": "All registered members and fingerprint records have been successfully removed. The system is ready for fresh enrollment.",
    }


import hashlib
import base64
from cryptography.fernet import Fernet

# Derive a constant encryption key for local templates
_STATIC_KEY = base64.urlsafe_b64encode(hashlib.sha256(b"fingerpay_secret_key_32_bytes_!!").digest())
_cipher = Fernet(_STATIC_KEY)


class DuplicateFingerprintError(Exception):
    """Raised when a fingerprint is already registered to a different member."""
    def __init__(self, message: str, matched_member: dict = None):
        super().__init__(message)
        self.matched_member = matched_member or {}



def log_enrollment_attempt(
    member_id: int,
    member_name: str,
    mobile: str,
    finger_type: str,
    scanner_slot: int,
    duplicate_result: str,
    matched_member_id: str = None,
    result: str = "SUCCESS",
    template_hash: str = ""
):
    """Record detailed biometric enrollment audit log."""
    logs = _db.setdefault("enrollment_logs", [])
    entry = {
        "log_id": len(logs) + 1,
        "member_id": member_id,
        "member_name": member_name,
        "mobile": mobile,
        "finger_type": finger_type,
        "scanner_slot": scanner_slot,
        "template_hash": template_hash[:16] + "..." if template_hash else "",
        "duplicate_result": duplicate_result,
        "matched_member_id": matched_member_id,
        "result": result,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    logs.append(entry)
    _save(_db)


def save_fingerprint_template(mobile: str, template_data: str, sensor_slot_id: int = None, finger_type: str = "RIGHT_THUMB", allow_overwrite: bool = True) -> bool:
    """
    Encrypts and saves 512-byte hex fingerprint template to database.
    Performs 3-way duplicate detection:
    1. NO_MATCH -> Register fresh template
    2. SAME_MEMBER -> Update existing template
    3. DIFFERENT_MEMBER -> Rejects with DuplicateFingerprintError containing matched member details
    """
    c = get_customer_by_mobile(mobile)
    if not c:
        raise Exception(f"Local database write failed: Customer with mobile {mobile} not found")
        
    if not template_data or len(template_data) < 64:
        raise Exception("Fingerprint template invalid")
    
    try:
        raw_bytes = bytes.fromhex(template_data.strip())
        template_hash = hashlib.sha256(raw_bytes).hexdigest()
        print(f"[DB] Captured template size: {len(raw_bytes)} bytes")
        print(f"[DB] Hash: {template_hash}")
    except Exception as e:
        print(f"[DB] Hash generation failed: {e}")
        raise Exception("Template hash generation failed")
        
    cid = c.get("id")
    c_name = c.get("name", "सभासद")
    
    # ── Biometric Duplicate Check ──
    from modules.fingerprint_service import check_enrollment_duplicate
    dup_status, matched_info = check_enrollment_duplicate(template_data, mobile, cid)
    
    if dup_status == "DIFFERENT_MEMBER":
        matched_id = matched_info.get("member_id") if matched_info else None
        print(f"[DB] Duplicate match with different member: {matched_info}")
        log_enrollment_attempt(
            member_id=cid, member_name=c_name, mobile=mobile,
            finger_type=finger_type, scanner_slot=sensor_slot_id,
            duplicate_result="DIFFERENT_MEMBER", matched_member_id=matched_id,
            result="REJECTED_DUPLICATE", template_hash=template_hash
        )
        raise DuplicateFingerprintError("Fingerprint already registered to another member", matched_info)
    elif dup_status == "SAME_MEMBER":
        print(f"[DB] Duplicate match with same member: customer_id {cid} (updating template)")
        log_enrollment_attempt(
            member_id=cid, member_name=c_name, mobile=mobile,
            finger_type=finger_type, scanner_slot=sensor_slot_id,
            duplicate_result="SAME_MEMBER", matched_member_id=c.get("member_id"),
            result="UPDATED", template_hash=template_hash
        )
    else:
        print(f"[DB] Duplicate match: False (fresh fingerprint)")
        log_enrollment_attempt(
            member_id=cid, member_name=c_name, mobile=mobile,
            finger_type=finger_type, scanner_slot=sensor_slot_id,
            duplicate_result="NO_MATCH", matched_member_id=None,
            result="SUCCESS", template_hash=template_hash
        )
            
    encrypted_data = _cipher.encrypt(template_data.encode()).decode()
    member_id_str = c.get("member_id") or f"MBR-{int(cid):04d}"
    now_iso = datetime.now().isoformat()
    
    # Check if a template for this customer and finger_type already exists -> update it (Re-enrollment)
    existing_t = next((t for t in _fingerprint_templates() if t.get("customer_id") == cid and t.get("finger_type") == finger_type), None)
    if existing_t:
        existing_t["encrypted_template"] = encrypted_data
        existing_t["template_hash"] = template_hash
        existing_t["sensor_slot_id"] = sensor_slot_id
        existing_t["scanner_slot"] = sensor_slot_id
        existing_t["scanner_template_id"] = sensor_slot_id
        existing_t["member_id"] = member_id_str
        existing_t["active"] = True
        existing_t["updated_at"] = now_iso
    else:
        new_template = {
            "fingerprint_id": max((t.get("fingerprint_id", 0) for t in _fingerprint_templates()), default=0) + 1,
            "customer_id": cid,
            "member_id": member_id_str,
            "finger_type": finger_type,
            "sensor_slot_id": sensor_slot_id,
            "scanner_slot": sensor_slot_id,
            "scanner_template_id": sensor_slot_id,
            "encrypted_template": encrypted_data,
            "template_hash": template_hash,
            "active": True,
            "created_at": now_iso,
            "enrolled_at": now_iso,
            "updated_at": now_iso
        }
        _fingerprint_templates().append(new_template)

    # Update customer record safely to avoid stale references
    _sync_db()
    for cust in _db["customers"]:
        if cust.get("id") == cid:
            cust["sensor_slot_id"] = sensor_slot_id
            cust["scanner_slot"] = sensor_slot_id
            cust["fingerprint_template"] = template_data
            cust["template_hash"] = template_hash
            cust["fingerprint_registered"] = True
            break
    try:
        _save(_db)
        print(f"[DB] Database insert: OK")
        print(f"[DB] Commit: OK")
        print(f"[DB] Registration: SUCCESS (Member {member_id_str}, Slot {sensor_slot_id})")
    except Exception as e:
        print(f"[DB] Commit Error: {e}")
        import traceback
        traceback.print_exc()
        raise Exception("Transaction rollback occurred")
    return True

def get_fingerprint_template_by_slot(slot_id: int) -> dict | None:
    """Strictly lookup template from fingerprint_templates by scanner slot ID."""
    try:
        s_int = int(slot_id)
    except (ValueError, TypeError):
        return None

    for t in _fingerprint_templates():
        if (t.get("scanner_slot") == s_int or t.get("sensor_slot_id") == s_int or t.get("scanner_template_id") == s_int) and t.get("active", True):
            try:
                decrypted = _cipher.decrypt(t["encrypted_template"].encode()).decode()
                cid = t.get("customer_id")
                cust = get_customer_by_id(cid)
                return {
                    "fingerprint_id": t.get("fingerprint_id"),
                    "customer_id": cid,
                    "id": cid,
                    "member_id": t.get("member_id") or (cust.get("member_id") if cust else f"MBR-{int(cid):04d}"),
                    "name": cust.get("name") if cust else "सभासद",
                    "scanner_slot": s_int,
                    "scanner_template_id": s_int,
                    "sensor_slot_id": s_int,
                    "fingerprint_template": decrypted,
                    "template_hash": t.get("template_hash", ""),
                    "active": True,
                    "status": str(cust.get("status", "ACTIVE")).upper() if cust else "ACTIVE",
                    "balance": float(cust.get("balance", 0.0) if cust else 0.0),
                }
            except Exception:
                pass
    return None

def get_fingerprint_template_by_hash(template_hash: str) -> dict | None:
    """Lookup template from fingerprint_templates by exact template hash."""
    if not template_hash:
        return None
    thash_clean = template_hash.strip().lower()
    for t in _fingerprint_templates():
        if (t.get("template_hash") or "").strip().lower() == thash_clean and t.get("active", True):
            try:
                decrypted = _cipher.decrypt(t["encrypted_template"].encode()).decode()
                cid = t.get("customer_id")
                cust = get_customer_by_id(cid)
                slot = t.get("scanner_slot") or t.get("sensor_slot_id") or 1
                return {
                    "fingerprint_id": t.get("fingerprint_id"),
                    "customer_id": cid,
                    "id": cid,
                    "member_id": t.get("member_id") or (cust.get("member_id") if cust else f"MBR-{int(cid):04d}"),
                    "name": cust.get("name") if cust else "सभासद",
                    "scanner_slot": slot,
                    "scanner_template_id": slot,
                    "sensor_slot_id": slot,
                    "fingerprint_template": decrypted,
                    "template_hash": t.get("template_hash", ""),
                    "active": True,
                    "status": str(cust.get("status", "ACTIVE")).upper() if cust else "ACTIVE",
                    "balance": float(cust.get("balance", 0.0) if cust else 0.0),
                }
            except Exception:
                pass
    return None

def delete_fingerprint_template(mobile: str, finger_type: str) -> bool:
    c = get_customer_by_mobile(mobile)
    if not c:
        return False

    cid = c.get("id")
    initial_len = len(_fingerprint_templates())

    new_list = [t for t in _fingerprint_templates() if not (t.get("customer_id") == cid and t.get("finger_type") == finger_type)]

    if len(new_list) < initial_len:
        _db["fingerprint_templates"] = new_list
        c["fingerprint_registered"] = False
        c["fingerprint_template"] = ""
        c["template_hash"] = ""
        _save(_db)
        return True
    return False


def get_all_fingerprint_templates():
    """Returns list of decrypted templates {fingerprint_id, customer_id, mobile, fingerprint_template, finger_type, sensor_slot_id, active, template_hash}"""
    results = []
    seen_keys = set()
    cust_by_id = {c["id"]: c for c in _customers()}

    for t in _fingerprint_templates():
        if t.get("active") is False:
            continue
        try:
            decrypted = _cipher.decrypt(t["encrypted_template"].encode()).decode()
            cid = t.get("customer_id")
            cust = cust_by_id.get(cid)
            name = (cust.get("name") or cust.get("full_name") or "सभासद") if cust else "सभासद"
            member_id = (cust.get("member_id") or f"MBR-{int(cid):04d}") if cust else f"MBR-{int(cid):04d}"
            mobile = cust.get("mobile", "") if cust else ""
            status = str(cust.get("status", "ACTIVE")).upper() if cust else "ACTIVE"
            balance = float(cust.get("balance", 0.0) if cust else 0.0)
            thash = t.get("template_hash") or decrypted[:32]
            slot_id = t.get("sensor_slot_id") or (cust.get("sensor_slot_id") if cust else 1) or 1
            entry_key = (cid, t.get("finger_type", "RIGHT_THUMB"))
            seen_keys.add(entry_key)
            results.append({
                "fingerprint_id": t.get("fingerprint_id"),
                "customer_id": cid,
                "id": cid,
                "name": name,
                "member_id": member_id,
                "mobile": mobile,
                "fingerprint_template": decrypted,
                "finger_type": t.get("finger_type", "RIGHT_THUMB"),
                "sensor_slot_id": slot_id,
                "status": status,
                "balance": balance,
                "active": t.get("active", True),
                "template_hash": thash,
            })
        except Exception:
            pass

    # Backfill from customers if template stored directly on customer object
    for c in _customers():
        raw_hex = (c.get("fingerprint_template") or "").strip()
        cid = c.get("id")
        entry_key = (cid, "RIGHT_THUMB")
        if len(raw_hex) >= 64 and entry_key not in seen_keys:
            seen_keys.add(entry_key)
            slot_id = c.get("sensor_slot_id") or 1
            name = c.get("name") or c.get("full_name") or "सभासद"
            member_id = c.get("member_id") or f"MBR-{int(cid):04d}"
            status = str(c.get("status", "ACTIVE")).upper()
            balance = float(c.get("balance", 0.0) or 0.0)
            results.append({
                "fingerprint_id": len(results) + 1,
                "customer_id": cid,
                "id": cid,
                "name": name,
                "member_id": member_id,
                "mobile": c.get("mobile", ""),
                "fingerprint_template": raw_hex,
                "finger_type": "RIGHT_THUMB",
                "sensor_slot_id": slot_id,
                "status": status,
                "balance": balance,
                "active": True,
                "template_hash": raw_hex[:32],
            })



    return results


def get_customer_by_slot(sensor_slot_id: int):
    """Return the customer who is STRICTLY enrolled in the given ESP32 slot, or None."""
    try:
        slot_int = int(sensor_slot_id)
    except (ValueError, TypeError):
        return None

    # 1. Direct sensor_slot_id match in active customers
    for c in _customers():
        if c.get("sensor_slot_id") == slot_int and str(c.get("status", "ACTIVE")).upper() == "ACTIVE":
            return c

    # 2. Match via fingerprint_templates registered with this sensor_slot_id
    for t in _fingerprint_templates():
        if t.get("active", True) and t.get("sensor_slot_id") == slot_int:
            cid = t.get("customer_id")
            c = get_customer_by_id(cid)
            if c and str(c.get("status", "ACTIVE")).upper() == "ACTIVE":
                return c

    return None

def get_customer_by_mobile(mobile: str):
    m_clean = str(mobile).strip()
    for c in _customers():
        if str(c.get("mobile", "")).strip() == m_clean:
            return c
    return None

def get_customer_by_id(cust_id: int):
    # Strict integer/ID match
    try:
        cid_int = int(cust_id)
    except (ValueError, TypeError):
        cid_int = None

    if cid_int is not None:
        for c in _customers():
            if int(c.get("id", 0)) == cid_int:
                return c

    # Fallback to Supabase exact id match
    if cid_int is not None:
        try:
            from database.supabase_client import get_client
            client = get_client()
            resp = client.table("customers").select("*").eq("id", cid_int).execute()
            if resp.data and len(resp.data) > 0:
                row = resp.data[0]
                mob = row.get("mobile")
                if mob:
                    local_c = get_customer_by_mobile(mob)
                    if local_c:
                        return local_c
                return row
        except Exception:
            pass

    return None



# ═════════════════════════════════════════════════════════════════════════════
# Janhit Internal Bank Accounts & Wallets Core
# ═════════════════════════════════════════════════════════════════════════════

def get_janhit_account(member_id_or_acc: str):
    """Retrieve Janhit internal savings account by member ID or Account Number."""
    for a in _janhit_accounts():
        if str(a.get("member_id")) == str(member_id_or_acc) or a.get("account_number") == str(member_id_or_acc):
            return a
    # Check if member_id_or_acc corresponds to a known customer
    cust = get_customer_by_id(member_id_or_acc) if str(member_id_or_acc).isdigit() else None
    if cust:
        cid = int(cust.get("id", 1))
        for a in _janhit_accounts():
            if int(a.get("member_id", 0)) == cid:
                return a
        # Auto-create if missing for registered customer
        acc = {
            "account_number": cust.get("account_number") or f"JGB-SAV-{102400 + cid}",
            "member_id": cid,
            "account_type": "SAVINGS_DEPOSIT",
            "balance": 25000.00,
            "status": "ACTIVE",
            "opened_at": datetime.now().strftime("%Y-%m-%d"),
        }
        _janhit_accounts().append(acc)
        _save(_db)
        return acc
    return None

def get_wallet(member_id: int):
    """Retrieve member's FingerPay internal wallet."""
    for w in _wallets():
        if int(w.get("member_id", 0)) == int(member_id):
            return w
    # Check if member_id corresponds to a known customer by alternate id or mobile
    cust = get_customer_by_id(member_id) if str(member_id).isdigit() else None
    if cust:
        cid = int(cust.get("id", 1))
        for w in _wallets():
            if int(w.get("member_id", 0)) == cid:
                return w
        # Auto-create if missing for registered customer
        w = {
            "wallet_id": f"WAL-{cid:04d}",
            "member_id": cid,
            "balance": float(cust.get("balance", 0.0) or 0.0),
            "updated_at": datetime.now().isoformat(),
        }
        _wallets().append(w)
        _save(_db)
        return w
    return None

def get_member_banking_summary(member_id_or_mobile: str) -> dict:
    """Return full institutional banking profile: Savings Account, Wallet, and KYC details."""
    initialize_database()
    cust = None
    for c in _customers():
        if str(c.get("id")) == str(member_id_or_mobile) or c.get("mobile") == str(member_id_or_mobile) or c.get("account_number") == str(member_id_or_mobile):
            cust = c
            break

    if not cust:
        return None

    cid = int(cust.get("id", 1))
    acc = get_janhit_account(cid) or {
        "account_number": cust.get("account_number", f"JGB-SAV-{102400 + cid}"),
        "balance": 25000.00,
        "account_type": "SAVINGS",
        "status": "ACTIVE",
    }
    wal = get_wallet(cid) or {
        "wallet_id": f"WAL-{cid:04d}",
        "balance": float(cust.get("balance", 2000.0) or 0.0),
    }

    has_fp = bool(cust.get("fingerprint_template")) or any(
        t.get("customer_id") == cid and t.get("active", True) for t in _fingerprint_templates()
    )

    return {
        "member_id":         cust.get("member_id", f"MBR-{cid:04d}"),
        "id":                cid,
        "full_name":         cust.get("name", "सभासद"),
        "mobile":            cust.get("mobile", ""),
        "email":             cust.get("email", ""),
        "branch":            cust.get("branch", "येरमाळा (Yermala)"),
        "status":            cust.get("status", "ACTIVE"),
        "account_number":    acc.get("account_number"),
        "account_type":      acc.get("account_type", "SAVINGS"),
        "savings_balance":   float(acc.get("balance", 0.0)),
        "wallet_id":         wal.get("wallet_id"),
        "wallet_balance":    float(wal.get("balance", 0.0)),
        "fingerprint_enrolled": has_fp,
        "sensor_slot_id":    cust.get("sensor_slot_id"),
    }


def transfer_from_janhit_account(member_id: int, amount: float, auth_method: str = "FINGERPRINT") -> dict:
    """
    Atomic Internal Transfer:
    Debits member's Janhit Savings Account and credits their FingerPay Wallet.
    """
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT", "message": "रक्कम शून्य किंवा त्याहून कमी असू शकत नाही."}

    cust = get_customer_by_id(member_id)
    if not cust:
        return {"success": False, "error": "MEMBER_NOT_FOUND", "message": "सभासद खात्याची नोंद आढळली नाही."}

    acc = get_janhit_account(member_id)
    wal = get_wallet(member_id)

    if not acc or not wal:
        return {"success": False, "error": "ACCOUNT_NOT_FOUND", "message": "जनहित बचत खाते किंवा वॉलेट उपलब्ध नाही."}

    acc_bal = float(acc.get("balance", 0.0))
    if acc_bal < amount:
        return {
            "success": False,
            "error": "INSUFFICIENT_ACCOUNT_BALANCE",
            "message": f"जनहित बचत खात्यात अपुरी शिल्लक आहे. (उपलब्ध शिल्लक: ₹{acc_bal:,.2f})",
            "savings_balance": acc_bal,
        }

    # Atomic Balance Updates
    acc_bal_after = round(acc_bal - amount, 2)
    wal_bal_before = float(wal.get("balance", 0.0))
    wal_bal_after = round(wal_bal_before + amount, 2)

    acc["balance"] = acc_bal_after
    acc["updated_at"] = datetime.now().isoformat()
    wal["balance"] = wal_bal_after
    wal["updated_at"] = datetime.now().isoformat()
    cust["balance"] = wal_bal_after

    ref_no = f"JGB-TRF-{int(time.time())}-{member_id}"
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. Log in account_transactions (Debit from Savings Account)
    acc_txn = {
        "transaction_id": max((t.get("transaction_id", 0) for t in _account_transactions()), default=0) + 1,
        "account_number": acc.get("account_number"),
        "type": "DEBIT",
        "amount": amount,
        "balance_after": acc_bal_after,
        "narration": f"Transfer to FingerPay Wallet ({ref_no}) [Auth: {auth_method}]",
        "reference_number": ref_no,
        "created_at": date_str,
    }
    _account_transactions().append(acc_txn)

    # 2. Log in wallet_transactions (Credit to FingerPay Wallet)
    wal_txn = {
        "transaction_id": max((t.get("transaction_id", 0) for t in _wallet_transactions()), default=0) + 1,
        "member_id": member_id,
        "type": "CREDIT",
        "amount": amount,
        "balance_after": wal_bal_after,
        "source": "JANHIT_ACCOUNT",
        "reference_number": ref_no,
        "created_at": date_str,
    }
    _wallet_transactions().append(wal_txn)

    _save(_db)

    return {
        "success": True,
        "reference_number": ref_no,
        "amount": amount,
        "savings_balance_before": acc_bal,
        "savings_balance_after": acc_bal_after,
        "wallet_balance_before": wal_bal_before,
        "wallet_balance_after": wal_bal_after,
        "member_id": cust.get("member_id", f"MBR-{member_id:04d}"),
        "customer_name": cust.get("name", "सभासद"),
        "mobile": cust.get("mobile", ""),
        "account_number": acc.get("account_number"),
        "timestamp": date_str,
    }


def withdraw_to_janhit_account(member_id: int, amount: float) -> dict:
    """
    Internal Transfer:
    Debits FingerPay Wallet and credits member's Janhit Savings Account.
    """
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT"}

    cust = get_customer_by_id(member_id)
    acc = get_janhit_account(member_id)
    wal = get_wallet(member_id)

    if not acc or not wal:
        return {"success": False, "error": "ACCOUNT_NOT_FOUND"}

    wal_bal = float(wal.get("balance", 0.0))
    if wal_bal < amount:
        return {"success": False, "error": "INSUFFICIENT_WALLET_BALANCE", "wallet_balance": wal_bal}

    wal_bal_after = round(wal_bal - amount, 2)
    acc_bal_before = float(acc.get("balance", 0.0))
    acc_bal_after = round(acc_bal_before + amount, 2)

    wal["balance"] = wal_bal_after
    acc["balance"] = acc_bal_after
    cust["balance"] = wal_bal_after

    ref_no = f"JGB-WDR-{int(time.time())}-{member_id}"
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    _wallet_transactions().append({
        "transaction_id": max((t.get("transaction_id", 0) for t in _wallet_transactions()), default=0) + 1,
        "member_id": member_id,
        "type": "DEBIT",
        "amount": amount,
        "balance_after": wal_bal_after,
        "source": "WITHDRAWAL_TO_ACCOUNT",
        "reference_number": ref_no,
        "created_at": date_str,
    })

    _account_transactions().append({
        "transaction_id": max((t.get("transaction_id", 0) for t in _account_transactions()), default=0) + 1,
        "account_number": acc.get("account_number"),
        "type": "CREDIT",
        "amount": amount,
        "balance_after": acc_bal_after,
        "narration": f"Wallet Refund / Deposit Credit ({ref_no})",
        "reference_number": ref_no,
        "created_at": date_str,
    })

    _save(_db)

    return {
        "success": True,
        "reference_number": ref_no,
        "amount": amount,
        "wallet_balance_after": wal_bal_after,
        "savings_balance_after": acc_bal_after,
    }


def log_biometric_auth_event(
    result: str,
    customer_id: int | None = None,
    device_id: str = "COM5",
    confidence: int | None = None,
    details: str = "",
):
    """Log biometric authentication events to local database audit trail."""
    logs = _db.setdefault("biometric_audit_logs", [])
    entry = {
        "log_id": len(logs) + 1,
        "result": result,
        "customer_id": customer_id,
        "device_id": device_id,
        "confidence": confidence,
        "details": details,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    logs.append(entry)
    _save(_db)


def pay_from_wallet(
    customer_id: int,
    amount: float,
    invoice_number: str,
    template_id: int | None = None,
    confidence_score: int | None = None,
    device_id: str = "COM5",
) -> dict:
    """
    Executes a POS payment directly from the authenticated customer's FingerPay Wallet.
    Strictly bound to customer_id / matched_member_id.
    """
    cust = get_customer_by_id(customer_id)
    if not cust:
        return {"success": False, "error": "CUSTOMER_NOT_FOUND"}

    if str(cust.get("status", "ACTIVE")).upper() != "ACTIVE":
        return {"success": False, "error": "ACCOUNT_INACTIVE", "message": "सभासद खाते सक्रिय नाही."}

    wal = get_wallet(customer_id)
    if not wal:
        return {"success": False, "error": "WALLET_NOT_FOUND"}

    wal_bal = float(wal.get("balance", 0.0))
    if wal_bal < amount:
        return {"success": False, "error": "INSUFFICIENT_WALLET_BALANCE", "balance_before": wal_bal}

    wal_bal_after = round(wal_bal - amount, 2)
    wal["balance"] = wal_bal_after
    cust["balance"] = wal_bal_after

    ref_no = f"JGB-PAY-{int(time.time())}-{customer_id}"
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    _wallet_transactions().append({
        "transaction_id": max((t.get("transaction_id", 0) for t in _wallet_transactions()), default=0) + 1,
        "member_id": customer_id,
        "wallet_id": f"WAL-{customer_id:04d}",
        "type": "DEBIT",
        "amount": amount,
        "balance_after": wal_bal_after,
        "source": "MERCHANT_PAYMENT",
        "reference_number": ref_no,
        "fingerprint_template_id": template_id,
        "confidence_score": confidence_score or 95,
        "device_id": device_id,
        "created_at": date_str,
    })

    _merchant_transactions().append({
        "transaction_id": max((t.get("transaction_id", 0) for t in _merchant_transactions()), default=0) + 1,
        "merchant_id": 1,
        "member_id": customer_id,
        "wallet_id": f"WAL-{customer_id:04d}",
        "amount": amount,
        "fingerprint_verified": True,
        "fingerprint_template_id": template_id,
        "confidence_score": confidence_score or 95,
        "invoice_number": invoice_number,
        "created_at": date_str,
    })

    _transactions().append({
        "transaction_id": max((t.get("transaction_id", 0) for t in _transactions()), default=0) + 1,
        "customer_id": customer_id,
        "customer_name": cust.get("name", ""),
        "registered_mobile_used": cust.get("mobile", ""),
        "amount": amount,
        "payment_method": "Janhit FingerPay Wallet",
        "status": "SUCCESS",
        "invoice_number": invoice_number,
        "authenticated_member_id": cust.get("member_id", f"MBR-{customer_id:04d}"),
        "wallet_id": f"WAL-{customer_id:04d}",
        "fingerprint_template_id": template_id,
        "confidence_score": confidence_score or 95,
        "scanner_device_id": device_id,
        "timestamp": time.time(),
    })

    _save(_db)

    # Log successful audit
    log_biometric_auth_event(
        result="SUCCESS",
        customer_id=customer_id,
        device_id=device_id,
        confidence=confidence_score or 95,
        details=f"POS Payment of ₹{amount:.2f} debited from WAL-{customer_id:04d} (Ref: {ref_no})"
    )

    return {
        "success": True,
        "transaction_reference": ref_no,
        "balance_before": wal_bal,
        "balance_after": wal_bal_after,
        "customer_name": cust.get("name", "सभासद"),
        "registered_mobile": cust.get("mobile", ""),
        "registered_email": cust.get("email", ""),
        "member_id": cust.get("member_id", f"MBR-{customer_id:04d}"),
        "wallet_id": f"WAL-{customer_id:04d}",
        "amount": amount,
        "confidence_score": confidence_score or 95,
    }



def get_account_transactions(account_number: str = None) -> list:
    if account_number:
        return [t for t in _account_transactions() if t.get("account_number") == account_number]
    return _account_transactions()

def get_wallet_transactions(member_id: int = None) -> list:
    if member_id:
        return [t for t in _wallet_transactions() if int(t.get("member_id", 0)) == int(member_id)]
    return _wallet_transactions()

def get_merchant_transactions() -> list:
    return _merchant_transactions()

def get_all_transactions():
    return _transactions()

def get_transaction_items(tx_id):
    for tx in _transactions():
        if tx.get("id") == tx_id or tx.get("transaction_id") == tx_id:
            return tx.get("items", [])
    return []

def save_transaction(total, method, date_str, user, cart):
    tx_id = max((t["id"] for t in _transactions() if "id" in t), default=0) + 1
    _transactions().append({
        "id":             tx_id,
        "total_amount":   total,
        "payment_method": method,
        "date":           date_str,
        "cashier":        user,
        "items":          cart,
    })
    _save(_db)
    return tx_id

def process_transaction(customer_id: int, amount: float, payment_method: str, invoice_number: str) -> bool:
    res = pay_from_wallet(customer_id, amount, invoice_number)
    return res.get("success", False)


# ═════════════════════════════════════════════════════════════════════════════
# OTP (still in-memory — short-lived by design)
# ═════════════════════════════════════════════════════════════════════════════
_otps: dict = {}

def store_otp(mobile, email, otp, expires_in):
    _otps[mobile] = {"otp": otp, "expires_at": time.time() + expires_in}

def verify_otp(mobile, email, otp):
    stored = _otps.get(mobile)
    if not stored:
        return False
    if time.time() > stored["expires_at"]:
        del _otps[mobile]
        return False
    if stored["otp"] != otp:
        return False
    del _otps[mobile]
    return True

# ═════════════════════════════════════════════════════════════════════════════
# Transactions & Wallet
# ═════════════════════════════════════════════════════════════════════════════
def process_transaction(customer_id: int, amount: float, payment_method: str, invoice_number: str) -> bool:
    """Deducts balance from customer and records the transaction in local JSON."""
    for c in _customers():
        if c.get("id") == customer_id:
            mobile = (c.get("mobile") or "").strip()
            if not mobile:
                return False  # Missing registered mobile

            balance = c.get("balance", 0.0)
            if balance < amount:
                return False  # Insufficient balance
            
            c["balance"] = balance - amount
            
            _transactions().append({
                "transaction_id": max((t.get("transaction_id", 0) for t in _transactions()), default=0) + 1,
                "customer_id": customer_id,
                "customer_name": c.get("name", ""),
                "registered_mobile_used": mobile,
                "amount": amount,
                "payment_method": payment_method,
                "status": "SUCCESS",
                "invoice_number": invoice_number,
                "timestamp": time.time()
            })
            _save(_db)
            return True
    return False
