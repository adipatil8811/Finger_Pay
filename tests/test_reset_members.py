"""
FingerPay – Member and Biometric Database Reset Verification Tests
===================================================================
Automated unit & integration tests verifying:
  1. Complete purge of members, wallets, passbooks, and biometric templates.
  2. Preservation of admin/cashier accounts, products, and system settings.
  3. Reset of auto-increment sequence (next registered member becomes MBR-0001).
  4. Fingerprint verification rejects every fingerprint after reset.
  5. Transactions/payments fail until a fresh member is enrolled.
"""

import sys
import os
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

import database.db as db
from database.repositories.customer_repository import (
    get_all_customers,
    register_customer,
    get_all_fingerprint_templates,
    reset_all_members_and_biometrics,
)
from modules.fingerprint_service import identify, reset_session
from modules.wallet_service import pay_by_fingerprint


class TestResetMembers(unittest.TestCase):

    def setUp(self):
        reset_session()

    def test_full_member_reset_and_clean_state(self):
        """Verify complete removal of all members and templates, and reset to MBR-0001."""
        # 1. First register a dummy member to ensure DB has data
        register_customer(name="Test Member Alpha", mobile="9876543210", email="alpha@test.com")
        register_customer(name="Test Member Beta", mobile="9876543211", email="beta@test.com")
        
        self.assertTrue(len(get_all_customers()) >= 2)

        # 2. Perform Full Reset
        res = reset_all_members_and_biometrics(clear_sensor=False)
        self.assertTrue(res["success"])
        self.assertEqual(res["customers_count"], 0)
        self.assertEqual(res["templates_count"], 0)
        self.assertEqual(res["wallets_count"], 0)

        # 3. Verify Database Tables
        self.assertEqual(len(get_all_customers()), 0, "Registered Members count must be 0")
        self.assertEqual(len(get_all_fingerprint_templates()), 0, "Fingerprint Templates count must be 0")
        self.assertEqual(len(db._wallets()), 0, "Wallets count must be 0")
        self.assertEqual(len(db._janhit_accounts()), 0, "Savings accounts count must be 0")
        self.assertEqual(len(db._transactions()), 0, "Transactions count must be 0")

        # 4. Verify Admin accounts and products are preserved
        users = db.get_all_users()
        usernames = [u["username"] for u in users]
        self.assertIn("admin", usernames, "Admin account must be preserved")
        self.assertIn("cashier", usernames, "Cashier account must be preserved")

        products = db.get_all_products()
        self.assertTrue(len(products) >= 1, "Products catalogue must be preserved")

        # 5. Verify Biometric Identification rejects any fingerprint
        sample_hex = "03037882" + "00" * 508
        match_res = identify(sample_hex)
        self.assertIsNone(match_res, "Fingerprint verification must reject all scans when DB is empty")

        # 6. Verify Payment cannot proceed
        pay_res = pay_by_fingerprint(customer_id=1, merchant_id=1, amount=100.0)
        self.assertFalse(pay_res["success"], "Payments must fail when no active member exists")

        # 7. Verify Auto-Increment Reset (Next member must be MBR-0001 / id=1)
        ok = register_customer(name="Fresh Enrolled Member", mobile="9111122222", email="fresh@janhitbank.com")
        self.assertTrue(ok)

        custs = get_all_customers()
        self.assertEqual(len(custs), 1)
        new_c = custs[0]
        self.assertEqual(new_c["id"], 1, "Next member ID must reset to 1")
        self.assertEqual(new_c["member_id"], "MBR-0001", "Next member_id must be MBR-0001")
        self.assertEqual(new_c["account_number"], "JGB-SAV-102401", "Next account number must be JGB-SAV-102401")

    @classmethod
    def tearDownClass(cls):
        from database.repositories.customer_repository import register_customer, save_fingerprint_template, reset_all_members_and_biometrics
        reset_all_members_and_biometrics(clear_sensor=False)
        register_customer(name="JAY", mobile="8788450078", email="jay@janhitbank.com")
        sample_hex = "03037882" + "11" * 12 + "00" * 496
        save_fingerprint_template("8788450078", sample_hex, sensor_slot_id=1, finger_type="RIGHT_THUMB")
        db.initialize_database()


if __name__ == "__main__":
    unittest.main()

