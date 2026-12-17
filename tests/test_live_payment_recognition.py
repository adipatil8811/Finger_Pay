"""
Test Live Member Identification and Payment Recognition
========================================================
Verifies that registered/enrolled members (e.g. JAY / MBR-0001) are correctly
recognized by both hardware slot lookup and 1:N biometric minutiae matching,
and that payments succeed without throwing 'Fingerprint not registered'.
"""

import sys
import os
import unittest
import json

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from modules.fingerprint_service import (
    identify_user_by_slot,
    get_enrolled_customers,
    identify,
    reset_session
)
from modules.wallet_service import pay_by_fingerprint, get_wallet_balance
import database.db as db


class TestLivePaymentRecognition(unittest.TestCase):

    def setUp(self):
        reset_session()
        from database.repositories.customer_repository import reset_all_members_and_biometrics, register_customer, save_fingerprint_template
        reset_all_members_and_biometrics(clear_sensor=False)
        register_customer(name="JAY", mobile="8788450078", email="jay@janhitbank.com")
        sample_hex = "03037882" + "11" * 12 + "00" * 496
        save_fingerprint_template("8788450078", sample_hex, sensor_slot_id=1, finger_type="RIGHT_THUMB")
        db.initialize_database()



    def test_enrolled_member_recognition(self):
        """Verify that enrolled member JAY is recognized and payment succeeds."""
        # 1. Check get_enrolled_customers
        enrolled = get_enrolled_customers()
        self.assertTrue(len(enrolled) >= 1, "Enrolled customers list must not be empty")

        jay_entry = next((e for e in enrolled if e.get("mobile") == "8788450078" or e.get("customer_id") == 1), None)
        self.assertIsNotNone(jay_entry, "JAY must be present in enrolled customers list")
        self.assertEqual(jay_entry.get("status"), "ACTIVE")
        self.assertEqual(jay_entry.get("member_id"), "MBR-0001")

        # 2. Check Hardware Slot Identification
        slot_cust = identify_user_by_slot(1)
        self.assertIsNotNone(slot_cust, "identify_user_by_slot(1) must resolve JAY")
        self.assertEqual(slot_cust.get("name"), "JAY")
        self.assertEqual(slot_cust.get("matched_member_id"), "MBR-0001")

        # 3. Check 1:N Biometric Template Identification
        live_hex = jay_entry.get("fingerprint_template")
        self.assertTrue(len(live_hex) >= 64)

        match_res = identify(live_hex)
        self.assertIsNotNone(match_res, "identify() must match JAY's fingerprint template")
        self.assertEqual(match_res.get("customer_id"), 1)
        self.assertEqual(match_res.get("name"), "JAY")
        self.assertEqual(match_res.get("matched_member_id"), "MBR-0001")
        self.assertTrue(match_res.get("confidence") >= 95)

        # 4. Check Payment Execution (e.g. ₹105.00)
        bal_before = get_wallet_balance(1)
        pay_res = pay_by_fingerprint(customer_id=1, merchant_id=1, amount=105.0)
        self.assertTrue(pay_res.get("success"), f"Payment failed: {pay_res.get('error')}")


        bal_after = get_wallet_balance(1)
        self.assertEqual(bal_after, bal_before - 105.0)


if __name__ == "__main__":
    unittest.main()
