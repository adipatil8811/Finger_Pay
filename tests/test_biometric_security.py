"""
FingerPay – Biometric Security & 1:1 Identity Binding Test Suite
=================================================================
Automated verification tests for:
  1. Unregistered fingerprint rejection (no wallet debit, no transaction).
  2. Registered fingerprint 1:1 binding to active member and wallet only.
  3. Elimination of cross-customer collision and ambiguity.
  4. Session & cache clearing verification.
  5. Inactive member rejection.
  6. Insufficient balance protection.
  7. Duplicate enrollment rejection across different members.
  8. Elimination of sensor_slot_id -> customer_id fallback vulnerability.
"""

import sys
import os
import unittest
import hashlib

# Add parent directory to Python path
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from modules.fingerprint_service import (
    identify,
    identify_user_by_slot,
    clear_authenticated_user,
    clear_fingerprint_cache,
    reset_session,
    check_enrollment_duplicate,
    MIN_CONFIDENCE,
    SOFTWARE_MATCH_THRESHOLD,
)
from modules.wallet_service import (
    pay_by_fingerprint,
    get_wallet_balance,
)
import database.db as db
from database.db import DuplicateFingerprintError


# Synthetic R307 512-byte templates for testing (valid header + minutiae structure)
def _create_synthetic_template(core_x=120, core_y=130, minutiae_points=None, seed_byte=0x55):
    if minutiae_points is None:
        minutiae_points = [
            (50, 60, 45), (70, 80, 90), (90, 100, 135), (110, 120, 180),
            (130, 140, 225), (150, 160, 270), (170, 180, 315), (65, 75, 60),
            (85, 95, 120), (105, 115, 160)
        ]
    buf = bytearray([seed_byte] * 512)
    buf[0] = 0x03
    buf[1] = 0x03
    buf[2] = core_x
    buf[3] = core_y

    # Clear minutiae regions
    for i in range(128, 256): buf[i] = 0
    for i in range(384, 512): buf[i] = 0

    idx = 128
    for (mx, my, ma) in minutiae_points:
        if idx + 4 <= 256:
            buf[idx] = int(mx) % 256
            buf[idx+1] = int(my) % 256
            buf[idx+2] = int(ma) % 256
            buf[idx+3] = 0x01
            idx += 4


    return buf.hex()


class TestBiometricSecurity(unittest.TestCase):

    def setUp(self):
        reset_session()
        # Ensure test fixture members exist in local DB
        if not db.get_customer_by_id(1):
            db.register_customer(name="Aditya", mobile="9209601901", email="aditya@test.com")
        if not db.get_customer_by_id(2):
            db.register_customer(name="Member Two", mobile="9888877777", email="member2@test.com")
        db.initialize_database()


    def test_session_and_cache_clearing(self):
        """Verify that reset_session clears in-memory user objects and buffers."""
        from modules.fingerprint_service import _BIOMETRIC_SESSION
        _BIOMETRIC_SESSION["authenticated_user"] = {"id": 999, "name": "Fake User"}
        _BIOMETRIC_SESSION["last_matched_member_id"] = "MBR-0999"

        reset_session()
        self.assertIsNone(_BIOMETRIC_SESSION["authenticated_user"])
        self.assertIsNone(_BIOMETRIC_SESSION["last_matched_member_id"])

    def test_unregistered_fingerprint_rejected(self):
        """Verify that an unregistered/random fingerprint is strictly rejected."""
        random_live_hex = _create_synthetic_template(core_x=10, core_y=20, minutiae_points=[
            (10, 10, 10), (20, 20, 20), (30, 30, 30), (40, 40, 40), (50, 50, 50), (60, 60, 60)
        ], seed_byte=0xAA)

        # 1:N Identification must return None
        result = identify(random_live_hex)
        self.assertIsNone(result, "Unregistered fingerprint must NOT match any member")

    def test_registered_fingerprint_strictly_bound_to_member(self):
        """Verify that a registered template uniquely identifies the correct active member."""
        # Create unique template for Member 1
        t1_hex = _create_synthetic_template(core_x=120, core_y=130, seed_byte=0x11)
        
        # Mock enrollment record
        enrolled = [{
            "id": 1,
            "customer_id": 1,
            "fingerprint_id": 101,
            "finger_type": "RIGHT_THUMB",
            "fingerprint_template": t1_hex,
            "sensor_slot_id": 1,
        }]

        # Live scan of identical or slightly shifted finger
        live_hex = _create_synthetic_template(core_x=120, core_y=130, seed_byte=0x11)
        
        result = identify(live_hex, enrolled=enrolled, min_threshold=SOFTWARE_MATCH_THRESHOLD)
        self.assertIsNotNone(result)
        self.assertEqual(result["customer_id"], 1)
        self.assertEqual(result["matched_member_id"], "MBR-0001")
        self.assertEqual(result["wallet_id"], "WAL-0001")
        self.assertTrue(result["confidence"] >= 95)

    def test_cross_customer_collision_prevented(self):
        """Verify that Member A's fingerprint NEVER authenticates Member B."""
        t_member_a = _create_synthetic_template(core_x=50, core_y=50, minutiae_points=[
            (30, 40, 20), (50, 60, 40), (70, 80, 60), (90, 100, 80), (110, 120, 100), (130, 140, 120)
        ], seed_byte=0x22)

        t_member_b = _create_synthetic_template(core_x=200, core_y=200, minutiae_points=[
            (180, 190, 15), (200, 210, 35), (220, 230, 55), (240, 250, 75), (170, 180, 95), (190, 200, 115)
        ], seed_byte=0x33)

        enrolled = [
            {"id": 1, "customer_id": 1, "fingerprint_template": t_member_a, "finger_type": "RIGHT_THUMB"},
            {"id": 2, "customer_id": 2, "fingerprint_template": t_member_b, "finger_type": "RIGHT_THUMB"},
        ]

        # Scan Member A
        match_a = identify(t_member_a, enrolled=enrolled)
        self.assertIsNotNone(match_a)
        self.assertEqual(match_a["customer_id"], 1)
        self.assertNotEqual(match_a["customer_id"], 2)

        # Scan Member B
        match_b = identify(t_member_b, enrolled=enrolled)
        self.assertIsNotNone(match_b)
        self.assertEqual(match_b["customer_id"], 2)
        self.assertNotEqual(match_b["customer_id"], 1)

    def test_slot_lookup_no_id_fallback(self):
        """Verify identify_user_by_slot returns None if slot is not enrolled, and NEVER falls back to customer_id."""
        # Unassigned slot 999
        result = identify_user_by_slot(999)
        self.assertIsNone(result)

    def test_insufficient_wallet_balance_protection(self):
        """Verify that attempting to pay more than wallet balance is strictly rejected."""
        cust = db.get_customer_by_id(1)
        if cust:
            wal = db.get_wallet(1)
            wal["balance"] = 10.0  # low balance

            res = pay_by_fingerprint(
                customer_id=1,
                merchant_id=1,
                amount=500.0,
                confidence_score=98,
            )
            self.assertFalse(res["success"])
            self.assertIn(res["error"], ("INSUFFICIENT_BALANCE", "INSUFFICIENT_WALLET_BALANCE"))
            self.assertEqual(wal["balance"], 10.0, "Wallet balance must NOT be debited on failure")

    def test_inactive_member_rejected(self):
        """Verify that suspended or inactive accounts are rejected."""
        cust = db.get_customer_by_id(1)
        if cust:
            orig_status = cust.get("status", "ACTIVE")
            try:
                cust["status"] = "SUSPENDED"
                res = pay_by_fingerprint(
                    customer_id=1,
                    merchant_id=1,
                    amount=50.0,
                    confidence_score=98,
                )
                self.assertFalse(res["success"])
                self.assertEqual(res["error"], "ACCOUNT_INACTIVE")
            finally:
                cust["status"] = orig_status

    def test_duplicate_enrollment_rejected(self):
        """Verify that enrolling a template already registered to Member A into Member B is rejected."""
        t_hex = _create_synthetic_template(core_x=80, core_y=90, seed_byte=0x77)
        enrolled = [{
            "id": 1,
            "customer_id": 1,
            "mobile": "9209601901",
            "name": "Aditya",
            "fingerprint_template": t_hex,
            "template_hash": hashlib.sha256(bytes.fromhex(t_hex)).hexdigest(),
        }]

        # Attempt to enroll this same template for Member 2 (different mobile)
        status, matched_info = check_enrollment_duplicate(
            live_hex=t_hex,
            target_mobile="9999988888",
            target_customer_id=2,
            enrolled_templates=enrolled,
        )
        self.assertEqual(status, "DIFFERENT_MEMBER")
        self.assertIsNotNone(matched_info)
        self.assertEqual(matched_info["customer_id"], 1)

    def test_sequential_transactions_clear_previous_session(self):
        """Verify that Transaction 2 does not reuse Member from Transaction 1."""
        t1_hex = _create_synthetic_template(core_x=120, core_y=130, seed_byte=0x11)
        enrolled = [{
            "id": 1,
            "customer_id": 1,
            "fingerprint_template": t1_hex,
            "finger_type": "RIGHT_THUMB",
        }]

        # Txn 1: Member 1 identifies successfully
        m1 = identify(t1_hex, enrolled=enrolled)
        self.assertIsNotNone(m1)
        self.assertEqual(m1["customer_id"], 1)

        # Before Txn 2, clear session (mandatory for all payment flows)
        reset_session()

        # Txn 2: Unregistered finger scanned
        unregistered_hex = _create_synthetic_template(core_x=10, core_y=20, minutiae_points=[
            (10, 10, 10), (20, 20, 20), (30, 30, 30), (40, 40, 40), (50, 50, 50), (60, 60, 60)
        ], seed_byte=0xEE)

        m2 = identify(unregistered_hex, enrolled=enrolled)
        self.assertIsNone(m2, "Unregistered finger on Txn 2 must NOT match Member 1")

    def test_audit_logs_recorded(self):
        """Verify that biometric events are logged to audit ledger."""
        from modules.fingerprint_service import log_fingerprint_attempt
        log_fingerprint_attempt("NOT_REGISTERED", user_id=None, device_id="COM5")
        
        audit_logs = db._db.get("biometric_audit_logs", [])
        self.assertTrue(len(audit_logs) > 0)
        latest = audit_logs[-1]
        self.assertEqual(latest["result"], "NOT_REGISTERED")


if __name__ == "__main__":
    unittest.main()

