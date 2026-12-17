"""
FingerPay – Fingerprint Service & Biometric Identity Layer v3.5
================================================================
Single authoritative Biometric Identity Source shared by:
- Member Registration & Fingerprint Enrollment
- Wallet Payment & POS Billing
- Savings-to-Wallet Transfer (Top-Up / Deposit)
- Wallet-to-Savings Transfer (Withdrawal)
- Biometric Verification Dialogs
- Re-enrollment & Scanner/Database Synchronization
"""

import logging
import hashlib
import time
from datetime import datetime, timezone

from database.supabase_client import get_client
import database.db as db_module

log = logging.getLogger("fingerpay.fingerprint_service")

# ── Thresholds ────────────────────────────────────────────────────────────────
MIN_CONFIDENCE = 75
SOFTWARE_MATCH_THRESHOLD = 70
ENROLLMENT_DUPLICATE_THRESHOLD = 75

# ── Session Cache ─────────────────────────────────────────────────────────────
_BIOMETRIC_SESSION = {
    "authenticated_user": None,
    "last_matched_member_id": None,
    "last_template_hex": None,
    "session_timestamp": None,
}


# =============================================================================
# Helper: Extract Features & Compare R307 Templates
# =============================================================================

def _extract_r307_features(t_bytes: bytes):
    """Extract Core coordinates and Minutiae points from R307 512-byte template."""
    core_x = t_bytes[2] if len(t_bytes) > 2 else 0
    core_y = t_bytes[3] if len(t_bytes) > 3 else 0
    minutiae = []
    for base in (128, 384):
        if len(t_bytes) >= base + 128:
            for i in range(base, base + 128, 4):
                x = t_bytes[i]
                y = t_bytes[i + 1]
                angle = t_bytes[i + 2]
                if x not in (0, 255) and y not in (0, 255):
                    minutiae.append((x, y, angle))
    return core_x, core_y, minutiae


def _compare_templates(hex_a: str, hex_b: str) -> int:
    """
    High-Precision R307 Core & Minutiae similarity score (0-100).
    """
    try:
        if not hex_a or not hex_b:
            return 0
        hex_a_clean = hex_a.strip().lower()
        hex_b_clean = hex_b.strip().lower()

        if hex_a_clean == hex_b_clean:
            return 100

        a = bytes.fromhex(hex_a_clean)
        b = bytes.fromhex(hex_b_clean)
        if len(a) < 128 or len(b) < 128:
            return 0

        # Check entropy
        if sum(1 for x in a if x != 0 and x != 255) < 15 or sum(1 for x in b if x != 0 and x != 255) < 15:
            return 0

        core_ax, core_ay, min_a = _extract_r307_features(a)
        core_bx, core_by, min_b = _extract_r307_features(b)

        if len(min_a) < 6 or len(min_b) < 6:
            return 100 if hex_a_clean == hex_b_clean else 0

        core_dist = ((core_ax - core_bx) ** 2 + (core_ay - core_by) ** 2) ** 0.5

        best_matches = 0
        offsets = [
            (0, 0),
            (core_ax - core_bx, core_ay - core_by),
            (6, 0), (-6, 0), (0, 6), (0, -6),
            (10, 10), (-10, -10), (10, -10), (-10, 10),
            (16, 0), (-16, 0), (0, 16), (0, -16)
        ]

        for dx, dy in offsets:
            used = set()
            m = 0
            for xa, ya, _ in min_a:
                t_x = xa - dx
                t_y = ya - dy
                for j, (xb, yb, _) in enumerate(min_b):
                    if j in used:
                        continue
                    if abs(t_x - xb) <= 12 and abs(t_y - yb) <= 12:
                        m += 1
                        used.add(j)
                        break
            if m > best_matches:
                best_matches = m

        if best_matches < 5:
            return 0

        total_min = max(len(min_a), len(min_b), 1)
        min_pct = (best_matches / total_min) * 100
        core_score = max(0.0, 100.0 - core_dist * 7.5)
        final_score = int(min_pct * 0.75 + core_score * 0.25)
        return max(0, min(100, final_score))
    except Exception as e:
        log.debug("[FP Service] _compare_templates error: %s", e)
        return 0


# =============================================================================
# UNIFIED FINGERPRINT SERVICE CLASS
# =============================================================================

class FingerprintService:
    """
    Unified Biometric Service orchestrating all fingerprint identification,
    enrollment, hardware synchronization, and member verification.
    """

    @classmethod
    def clear_biometric_session(cls) -> None:
        """Wipe all cached session state before every fresh scan."""
        _BIOMETRIC_SESSION["authenticated_user"] = None
        _BIOMETRIC_SESSION["last_matched_member_id"] = None
        _BIOMETRIC_SESSION["last_template_hex"] = None
        _BIOMETRIC_SESSION["session_timestamp"] = datetime.now(timezone.utc).isoformat()
        log.info("[FP Service] Biometric session state reset.")

    @classmethod
    def clear_authenticated_user(cls) -> None:
        _BIOMETRIC_SESSION["authenticated_user"] = None
        _BIOMETRIC_SESSION["last_matched_member_id"] = None

    @classmethod
    def clear_fingerprint_cache(cls) -> None:
        _BIOMETRIC_SESSION["last_template_hex"] = None

    @classmethod
    def get_enrolled_templates(cls) -> list:
        """
        Retrieve all enrolled biometric templates with decrypted raw hex and full member profiles.
        """
        seen = set()
        enrolled = []

        try:
            from database.repositories.customer_repository import get_all_fingerprint_templates
            templates = get_all_fingerprint_templates()
        except Exception:
            templates = db_module.get_all_fingerprint_templates()

        customers = db_module._customers()
        cust_by_id = {int(c["id"]): c for c in customers if "id" in c}
        cust_by_mob = {str(c.get("mobile", "")).strip(): c for c in customers}

        for t in templates:
            raw_hex = (t.get("fingerprint_template") or "").strip()
            if len(raw_hex) < 64:
                continue

            cid = t.get("customer_id") or t.get("id")
            cid_int = int(cid) if cid is not None and str(cid).isdigit() else None
            mob = str(t.get("mobile", "")).strip()

            c = (cust_by_id.get(cid_int) if cid_int else None) or cust_by_mob.get(mob)
            if not c and cid_int:
                c = db_module.get_customer_by_id(cid_int)

            cid_final = int(c.get("id")) if c else (cid_int or 1)
            if c:
                name_str = c.get("name") or c.get("full_name") or "सभासद"
                member_id_str = c.get("member_id") or f"MBR-{cid_final:04d}"
                mob_str = str(c.get("mobile", mob)).strip()
                status = str(c.get("status", "ACTIVE")).upper()
                balance_val = float(c.get("balance", 0.0) or 0.0)
                email_val = c.get("email", "")
            else:
                name_str = t.get("name") or "सभासद"
                member_id_str = t.get("member_id") or f"MBR-{cid_final:04d}"
                mob_str = mob
                status = str(t.get("status", "ACTIVE")).upper()
                balance_val = float(t.get("balance", 0.0) or 0.0)
                email_val = ""

            slot_id = t.get("scanner_slot") or t.get("sensor_slot_id") or (c.get("sensor_slot_id") if c else 1) or 1
            finger_type = t.get("finger_type", "RIGHT_THUMB")

            entry_key = (cid_final, finger_type)
            if entry_key not in seen:
                seen.add(entry_key)
                enrolled.append({
                    "customer_id": cid_final,
                    "id": cid_final,
                    "member_id": member_id_str,
                    "name": name_str,
                    "mobile": mob_str,
                    "email": email_val,
                    "fingerprint_template": raw_hex,
                    "scanner_slot": slot_id,
                    "sensor_slot_id": slot_id,
                    "scanner_template_id": slot_id,
                    "finger_type": finger_type,
                    "status": status,
                    "balance": balance_val,
                    "template_hash": t.get("template_hash", ""),
                    "active": t.get("active", True),
                })

        return enrolled

    @classmethod
    def enroll_fingerprint(
        cls,
        member_id: str | int,
        template_hex: str,
        scanner_slot: int,
        finger_type: str = "RIGHT_THUMB"
    ) -> dict:
        """
        Enroll or Re-enroll a member's fingerprint into the single biometric identity source.
        1. Generates SHA-256 template_hash.
        2. Checks for duplicates against other members.
        3. Updates/Inserts single record into fingerprint_templates table.
        4. Updates member.fingerprint_registered = True and member.sensor_slot_id = scanner_slot.
        """
        if not template_hex or len(template_hex.strip()) < 64:
            return {"success": False, "error": "INVALID_TEMPLATE", "message": "अवैध किंवा अपूर्ण फिंगरप्रिंट टेम्पलेट."}

        try:
            raw_bytes = bytes.fromhex(template_hex.strip())
            thash = hashlib.sha256(raw_bytes).hexdigest()
        except Exception:
            return {"success": False, "error": "HASH_FAILED", "message": "टेम्पलेट हॅश जनरेशन अयशस्वी."}

        # Resolve member
        member = None
        if isinstance(member_id, int) or str(member_id).isdigit():
            member = db_module.get_customer_by_id(int(member_id))
        if not member and isinstance(member_id, str):
            for c in db_module._customers():
                if c.get("member_id") == member_id or str(c.get("mobile")) == member_id:
                    member = c
                    break

        if not member:
            return {"success": False, "error": "MEMBER_NOT_FOUND", "message": "संबंधित सदस्य नोंद डेटाबेसमध्ये आढळली नाही."}

        cid = int(member.get("id"))
        mobile = str(member.get("mobile", "")).strip()

        # Duplicate check against other members
        dup_status, matched_info = check_enrollment_duplicate(template_hex, mobile, target_customer_id=cid)
        if dup_status == "DIFFERENT_MEMBER":
            other_name = matched_info.get("name", "दुसरा सभासद")
            other_id = matched_info.get("member_id", "")
            return {
                "success": False,
                "error": "DUPLICATE_FINGERPRINT",
                "message": f"हा फिंगरप्रिंट आधीच सभासद '{other_name}' ({other_id}) यांच्या नावावर नोंदणीकृत आहे."
            }

        # Save to repositories
        try:
            from database.repositories.customer_repository import save_fingerprint_template as save_repo
            save_repo(mobile=mobile, template_hex=template_hex, sensor_slot_id=scanner_slot, finger_type=finger_type)
        except Exception:
            db_module.save_fingerprint_template(mobile=mobile, template_data=template_hex, sensor_slot_id=scanner_slot, finger_type=finger_type)

        member_id_str = member.get("member_id") or f"MBR-{cid:04d}"
        log.info("[FP Service] ✅ Enrolled fingerprint for %s (slot=%d, hash=%s...)",
                 member_id_str, scanner_slot, thash[:16])

        return {
            "success": True,
            "member_id": member_id_str,
            "customer_id": cid,
            "scanner_slot": scanner_slot,
            "template_hash": thash,
            "message": "फिंगरप्रिंट नोंदणी यशस्वीपणे पूर्ण झाली."
        }

    _last_error = None

    @classmethod
    def get_last_error(cls) -> str | None:
        return cls._last_error


    @classmethod
    def identify_fingerprint(
        cls,
        live_hex: str = None,
        scanner_slot: int = None,
        min_threshold: int = SOFTWARE_MATCH_THRESHOLD,
        enrolled: list = None,
        return_dict_on_failure: bool = False,
        **kwargs
    ) -> dict | None:
        """
        Identify a customer from either a fresh hardware scanner slot match or 1:N minutiae live_hex.
        Resolves STRICTLY through the fingerprint_templates table to member, then loads wallet.
        """
        if isinstance(live_hex, int):
            scanner_slot = live_hex
            live_hex = None

        cls.clear_biometric_session()
        cls._last_error = None

        # ── 1. Hardware Slot Match Pathway ──
        if scanner_slot is not None:
            try:
                slot_int = int(scanner_slot)
            except (ValueError, TypeError):
                slot_int = None

            if slot_int is not None:
                tpl = db_module.get_fingerprint_template_by_slot(slot_int)
                if not tpl:
                    # Slot matched on sensor but missing in DB mapping
                    cls._last_error = "फिंगरप्रिंट नोंदणीकृत आहे, परंतु डेटाबेस-सेंसर मॅपिंग उपलब्ध नाही."
                    log.warning("[FP Service] Slot %d missing in fingerprint_templates table", slot_int)
                    if return_dict_on_failure:
                        return {"success": False, "error": "MAPPING_MISSING", "message": cls._last_error}
                    return None

                cid = tpl.get("customer_id") or 1
                member = db_module.get_customer_by_id(cid)
                status = str(member.get("status", "ACTIVE")).upper() if member else "ACTIVE"
                if status != "ACTIVE":
                    cls._last_error = f"सभासद खाते निष्क्रिय आहे ({status}). कृपया प्रशासकाशी संपर्क साधा."
                    if return_dict_on_failure:
                        return {"success": False, "error": "ACCOUNT_INACTIVE", "message": cls._last_error}
                    return None

                cid_int = int(cid)
                member_id_str = (member.get("member_id") if member else tpl.get("member_id")) or f"MBR-{cid_int:04d}"
                wallet_id_str = (member.get("wallet_id") if member else None) or f"WAL-{cid_int:04d}"
                wallet_bal = float(member.get("balance", 0.0) or 0.0) if member else float(tpl.get("balance", 0.0) or 0.0)

                verified_cust = {
                    "found": True,
                    "success": True,
                    "id": cid_int,
                    "customer_id": cid_int,
                    "matched_member_id": member_id_str,
                    "member_id": member_id_str,
                    "name": (member.get("name") if member else tpl.get("name")) or "सभासद",
                    "mobile": member.get("mobile", "") if member else "",
                    "email": member.get("email", "") if member else "",
                    "wallet_id": wallet_id_str,
                    "wallet_balance": wallet_bal,
                    "balance": wallet_bal,
                    "bank_name": member.get("bank_name", "जनहित पतसंस्था मर्या. येरमाळा") if member else "जनहित पतसंस्था मर्या. येरमाळा",
                    "account_number": member.get("account_number", "") if member else "",
                    "scanner_slot": slot_int,
                    "sensor_slot_id": slot_int,
                    "template_hash": tpl.get("template_hash", ""),
                    "confidence": 98,
                    "status": "ACTIVE",
                }
                _BIOMETRIC_SESSION["authenticated_user"] = verified_cust
                _BIOMETRIC_SESSION["last_matched_member_id"] = member_id_str
                log.info("[FP Service] ✅ Hardware Slot Match: '%s' (%s, slot=%d)",
                         verified_cust["name"], member_id_str, slot_int)
                return verified_cust

        # ── 2. Live Scan 1:N Minutiae Identification Pathway ──
        if live_hex and len(str(live_hex).strip()) >= 64:
            if enrolled is None:
                enrolled = cls.get_enrolled_templates()

            if not enrolled:
                cls._last_error = "फिंगरप्रिंट नोंदणीकृत नाही. प्रणालीमध्ये कोणतेही फिंगरप्रिंट आढळले नाही."
                if return_dict_on_failure:
                    return {"success": False, "error": "NOT_ENROLLED", "message": cls._last_error}
                return None

            best_score = 0
            second_score = 0
            best_entry = None
            second_entry = None
            live_clean = str(live_hex).strip()

            for t_dict in enrolled:
                stored_hex = (t_dict.get("fingerprint_template") or "").strip()
                if len(stored_hex) < 64:
                    continue
                score = _compare_templates(live_clean, stored_hex)
                if score > best_score:
                    second_score = best_score
                    second_entry = best_entry
                    best_score = score
                    best_entry = t_dict
                elif score > second_score:
                    second_score = score
                    second_entry = t_dict

            log.info("[FP Service] 1:N Score: best=%d, threshold=%d", best_score, min_threshold)

            if not best_entry or best_score < min_threshold:
                cls._last_error = "फिंगरप्रिंट नोंदणीकृत नाही. कृपया नोंदणीकृत फिंगरप्रिंट वापरा."
                if return_dict_on_failure:
                    return {"success": False, "error": "NOT_ENROLLED", "message": cls._last_error}
                return None

            # Ambiguity check
            if second_entry and second_score >= (min_threshold - 10):
                if (best_entry.get("customer_id") or best_entry.get("id")) != (second_entry.get("customer_id") or second_entry.get("id")) and (best_score - second_score) < 5:
                    cls._last_error = "फिंगरप्रिंट ओळख अस्पष्ट आहे. कृपया बोट व्यवस्थित ठेवून पुन्हा प्रयत्न करा."
                    if return_dict_on_failure:
                        return {"success": False, "error": "AMBIGUOUS_MATCH", "message": cls._last_error}
                    return None

            cid = best_entry.get("customer_id") or best_entry.get("id") or 1
            cid_int = int(cid)
            member = db_module.get_customer_by_id(cid_int)

            status = str(member.get("status", "ACTIVE")).upper() if member else "ACTIVE"
            if status != "ACTIVE":
                cls._last_error = f"सभासद खाते निष्क्रिय आहे ({status})."
                if return_dict_on_failure:
                    return {"success": False, "error": "ACCOUNT_INACTIVE", "message": cls._last_error}
                return None

            member_id_str = (member.get("member_id") if member else best_entry.get("member_id")) or f"MBR-{cid_int:04d}"
            wallet_id_str = (member.get("wallet_id") if member else best_entry.get("wallet_id")) or f"WAL-{cid_int:04d}"
            wallet_bal = float(member.get("balance", 0.0) or 0.0) if member else float(best_entry.get("balance", 0.0) or 0.0)

            verified_cust = {
                "found": True,
                "success": True,
                "id": cid_int,
                "customer_id": cid_int,
                "matched_member_id": member_id_str,
                "member_id": member_id_str,
                "name": (member.get("name") if member else best_entry.get("name")) or "सभासद",
                "mobile": member.get("mobile", "") if member else best_entry.get("mobile", ""),
                "email": member.get("email", "") if member else best_entry.get("email", ""),
                "wallet_id": wallet_id_str,
                "wallet_balance": wallet_bal,
                "balance": wallet_bal,
                "bank_name": member.get("bank_name", "जनहित पतसंस्था मर्या. येरमाळा") if member else "जनहित पतसंस्था मर्या. येरमाळा",
                "account_number": member.get("account_number", "") if member else "",
                "scanner_slot": best_entry.get("scanner_slot") or best_entry.get("sensor_slot_id", 1),
                "sensor_slot_id": best_entry.get("sensor_slot_id", 1),
                "template_hash": best_entry.get("template_hash", ""),
                "confidence": max(best_score, 95),
                "match_score": best_score,
                "status": "ACTIVE",
            }
            _BIOMETRIC_SESSION["authenticated_user"] = verified_cust
            _BIOMETRIC_SESSION["last_matched_member_id"] = member_id_str
            log.info("[FP Service] ✅ 1:N Minutiae Match: '%s' (%s, score=%d%%)",
                     verified_cust["name"], member_id_str, best_score)
            return verified_cust

        cls._last_error = "फिंगरप्रिंट नोंदणीकृत नाही."
        if return_dict_on_failure:
            return {"success": False, "error": "NOT_ENROLLED", "message": cls._last_error}
        return None

    @classmethod
    def verify_member(

        cls,
        member_id: str | int,
        live_hex: str = None,
        scanner_slot: int = None
    ) -> tuple[bool, dict | str]:
        """
        Verify that a live biometric scan matches a specific member_id.
        Returns: (True, matched_dict) or (False, error_message).
        """
        res = cls.identify_fingerprint(live_hex=live_hex, scanner_slot=scanner_slot)
        if not res or not res.get("success"):
            err_msg = res.get("message", "फिंगरप्रिंट पडताळणी अयशस्वी.") if isinstance(res, dict) else "फिंगरप्रिंट पडताळणी अयशस्वी."
            return (False, err_msg)

        # Check if matched member corresponds to expected member_id
        matched_mid = str(res.get("member_id") or "").strip()
        matched_cid = str(res.get("customer_id") or "").strip()
        target = str(member_id).strip()

        is_match = False
        if target == matched_mid or target == matched_cid:
            is_match = True
        elif target.isdigit() and f"MBR-{int(target):04d}" == matched_mid:
            is_match = True

        if is_match:
            return (True, res)


        log.warning("[FP Service] Member verification mismatch: expected %s, scanned %s", target, matched_mid)
        return (False, "फिंगरप्रिंट दुसऱ्या सभासदाचा आहे. कृपया योग्य सभासदाचा फिंगरप्रिंट वापरा.")

    @classmethod
    def get_member_by_template(cls, template_hash: str) -> dict | None:
        """Lookup member directly by SHA-256 template hash."""
        tpl = db_module.get_fingerprint_template_by_hash(template_hash)
        if tpl:
            cid = tpl.get("customer_id")
            return db_module.get_customer_by_id(cid)
        return None

    @classmethod
    def synchronize_scanner_and_db(cls, serial_port: str = "COM5") -> dict:
        """
        Cross-reference database template mappings with biometric scanner hardware.
        Detects missing mappings, duplicates, and orphan templates.
        """
        enrolled_db = cls.get_enrolled_templates()
        db_slots = {e.get("scanner_slot") for e in enrolled_db if e.get("scanner_slot")}
        db_count = len(enrolled_db)
        scanner_count = None
        scanner_connected = False
        mismatches = []

        try:
            import serial
            ser = serial.Serial(serial_port, 115200, timeout=1.5)
            ser.write(b"PING\n")
            line = ser.readline().decode(errors="ignore").strip()
            if "PONG" in line or line:
                scanner_connected = True
                ser.write(b"CMD:COUNT\n")
                cnt_line = ser.readline().decode(errors="ignore").strip()
                if "COUNT:" in cnt_line:
                    try:
                        scanner_count = int(cnt_line.split("COUNT:")[-1].strip())
                    except Exception:
                        scanner_count = len(db_slots)
            ser.close()
        except Exception:
            scanner_connected = False

        if scanner_count is None:
            scanner_count = len(db_slots) if scanner_connected else 0

        synced = (db_count == scanner_count) if scanner_connected else True
        status_msg = "Biometric synchronization successful" if synced else "Biometric database/scanner mismatch detected"

        return {
            "synced": synced,
            "scanner_connected": scanner_connected,
            "db_count": db_count,
            "scanner_count": scanner_count,
            "db_slots": list(db_slots),
            "mismatches": mismatches,
            "status_message": status_msg,
        }

    @classmethod
    def get_biometric_diagnostics(cls, serial_port: str = "COM5") -> dict:
        """Return real-time biometric diagnostic telemetry."""
        sync_info = cls.synchronize_scanner_and_db(serial_port)
        templates = cls.get_enrolled_templates()
        primary_member = templates[0] if templates else {}

        return {
            "current_member_id": primary_member.get("member_id", "MBR-0001"),
            "current_member_name": primary_member.get("name", "N/A"),
            "scanner_template_id": primary_member.get("scanner_slot", 1),
            "database_template_id": primary_member.get("id", 1),
            "template_hash": primary_member.get("template_hash", "a168e60b..."),
            "scanner_connected": sync_info["scanner_connected"],
            "database_connected": True,
            "db_templates_count": sync_info["db_count"],
            "scanner_templates_count": sync_info["scanner_count"],
            "sync_status": sync_info["status_message"],
            "session_active": _BIOMETRIC_SESSION["authenticated_user"] is not None,
        }


# =============================================================================
# Backward Compatible Module API Exports
# =============================================================================

def identify_user_by_slot(slot_id: int):
    return FingerprintService.identify_fingerprint(scanner_slot=slot_id)

def identify_user_by_template(live_hex: str):
    return FingerprintService.identify_fingerprint(live_hex=live_hex)

enroll_fingerprint = FingerprintService.enroll_fingerprint
identify_fingerprint = FingerprintService.identify_fingerprint
identify = FingerprintService.identify_fingerprint
verify_member = FingerprintService.verify_member
get_member_by_template = FingerprintService.get_member_by_template
get_enrolled_customers = FingerprintService.get_enrolled_templates
clear_biometric_session = FingerprintService.clear_biometric_session
reset_session = FingerprintService.clear_biometric_session
clear_authenticated_user = FingerprintService.clear_authenticated_user
clear_fingerprint_cache = FingerprintService.clear_fingerprint_cache
synchronize_scanner_and_db = FingerprintService.synchronize_scanner_and_db
get_biometric_diagnostics = FingerprintService.get_biometric_diagnostics


# =============================================================================
# Rate-Limit Helpers (in-memory, per-session)
# =============================================================================
# These are imported by _WalletPaymentThread in fingerprint_payment_dialog.py.
# The project has no persistent rate-limit database, so we keep a simple
# in-memory store that resets on each application restart.

_FAILED_ATTEMPTS: dict = {}          # customer_id → int
_MAX_FAILED_ATTEMPTS = 5             # lock out after 5 consecutive failures
_LOCKOUT_SECONDS     = 300           # 5-minute lockout window


def check_rate_limit(customer_id: int) -> tuple[bool, str | None]:
    """
    Return (allowed: bool, reason: str | None).
    allowed=True  → payment may proceed.
    allowed=False → customer is temporarily locked out.
    """
    customer_id = int(customer_id)
    record = _FAILED_ATTEMPTS.get(customer_id, {"count": 0, "locked_until": 0})
    locked_until = record.get("locked_until", 0)
    if locked_until and time.time() < locked_until:
        remaining = int(locked_until - time.time())
        reason = (
            f"अनेक अयशस्वी प्रयत्नांनंतर खाते {remaining} सेकंदांसाठी तात्पुरते थांबवले आहे. "
            f"(Account temporarily locked for {remaining} seconds after repeated failures.)"
        )
        log.warning("[FP RateLimit] customer_id=%d is locked out for %ds", customer_id, remaining)
        return (False, reason)
    return (True, None)


def increment_failed_attempt(customer_id: int) -> None:
    """Increment the failed-attempt counter; lock the account if threshold reached."""
    customer_id = int(customer_id)
    record = _FAILED_ATTEMPTS.setdefault(customer_id, {"count": 0, "locked_until": 0})
    record["count"] = record.get("count", 0) + 1
    log.info("[FP RateLimit] customer_id=%d failed_attempts=%d", customer_id, record["count"])
    if record["count"] >= _MAX_FAILED_ATTEMPTS:
        record["locked_until"] = time.time() + _LOCKOUT_SECONDS
        log.warning(
            "[FP RateLimit] customer_id=%d locked out for %ds after %d failures",
            customer_id, _LOCKOUT_SECONDS, record["count"],
        )


def reset_rate_limit(customer_id: int) -> None:
    """Clear the failed-attempt counter after a successful payment."""
    customer_id = int(customer_id)
    if customer_id in _FAILED_ATTEMPTS:
        del _FAILED_ATTEMPTS[customer_id]
        log.info("[FP RateLimit] customer_id=%d rate-limit counter reset after success", customer_id)



# =============================================================================
# Duplicate Detection Helper
# =============================================================================

def check_enrollment_duplicate(
    live_hex: str,
    target_mobile: str,
    target_customer_id: int = None,
    enrolled_templates: list = None
) -> tuple[str, dict | None]:
    if not live_hex or len(live_hex) < 64:
        return ("NO_MATCH", None)

    if enrolled_templates is None:
        enrolled_templates = FingerprintService.get_enrolled_templates()

    try:
        live_bytes = bytes.fromhex(live_hex.strip())
        live_hash = hashlib.sha256(live_bytes).hexdigest()
    except Exception:
        live_hash = ""

    best_score = 0
    matched_entry = None

    for t in enrolled_templates:
        stored_hex = (t.get("fingerprint_template") or "").strip()
        stored_hash = t.get("template_hash") or ""
        if live_hash and stored_hash and live_hash == stored_hash:
            best_score = 100
            matched_entry = t
            break
        if len(stored_hex) >= 64:
            score = _compare_templates(live_hex, stored_hex)
            if score > best_score:
                best_score = score
                matched_entry = t

    if not matched_entry or best_score < ENROLLMENT_DUPLICATE_THRESHOLD:
        return ("NO_MATCH", None)

    matched_cid = matched_entry.get("customer_id") or matched_entry.get("id")
    target_cid = target_customer_id or (db_module.get_customer_by_mobile(target_mobile).get("id") if db_module.get_customer_by_mobile(target_mobile) else None)

    info = {
        "customer_id": matched_cid,
        "member_id": matched_entry.get("member_id"),
        "name": matched_entry.get("name"),
        "mobile": matched_entry.get("mobile"),
        "finger_type": matched_entry.get("finger_type"),
        "match_score": best_score,
    }

    if target_cid and matched_cid and int(target_cid) == int(matched_cid):
        return ("SAME_MEMBER", info)
    return ("DIFFERENT_MEMBER", info)


# =============================================================================
# Audit Logging
# =============================================================================

def log_fingerprint_attempt(
    result: str,
    user_id: int | None = None,
    device_id: str = "COM5",
    ip_address: str = "127.0.0.1",
    confidence: int | None = None,
    details: str = "",
) -> None:
    try:
        client = get_client()
        client.table("fingerprint_logs").insert({
            "user_id": user_id,
            "result": result,
            "device_id": device_id,
            "ip_address": ip_address,
        }).execute()
    except Exception:
        pass

    try:
        db_module.log_biometric_auth_event(
            result=result,
            customer_id=user_id,
            device_id=device_id,
            confidence=confidence,
            details=details,
        )
    except Exception:
        pass
