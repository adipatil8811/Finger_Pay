"""
Unit Tests for Unified FingerprintService Architecture
======================================================
Tests:
1. Single biometric identity source (FingerprintService).
2. Fresh enrollment & re-enrollment deduplication.
3. Strict slot-to-member identity resolution via fingerprint_templates table.
4. 1:N minutiae template identification.
5. Exact template_hash lookup (get_member_by_template).
6. Member verification (verify_member).
7. Biometric database/scanner synchronization audit & diagnostics.
"""

import sys
import os
import unittest
import json

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from modules.fingerprint_service import FingerprintService
import database.db as db


class TestFingerprintServiceUnified(unittest.TestCase):

    def setUp(self):
        FingerprintService.clear_biometric_session()
        from database.repositories.customer_repository import reset_all_members_and_biometrics, register_customer, save_fingerprint_template
        reset_all_members_and_biometrics(clear_sensor=False)
        register_customer(name="JAY", mobile="8788450078", email="jay@janhitbank.com")
        sample_hex = "03037882" + "11" * 12 + "00" * 496
        save_fingerprint_template("8788450078", sample_hex, sensor_slot_id=1, finger_type="RIGHT_THUMB")
        db.initialize_database()



    def test_01_enrolled_templates_retrieval(self):
        """Verify get_enrolled_templates returns complete member profiles."""
        enrolled = FingerprintService.get_enrolled_templates()
        self.assertTrue(len(enrolled) >= 1, "Must contain at least 1 enrolled member")
        
        jay = next((e for e in enrolled if e.get("member_id") == "MBR-0001" or e.get("customer_id") == 1), None)
        self.assertIsNotNone(jay, "JAY must be in enrolled templates")
        self.assertEqual(jay.get("name"), "JAY")
        self.assertEqual(jay.get("status"), "ACTIVE")
        self.assertEqual(jay.get("scanner_slot"), 1)
        self.assertTrue(len(jay.get("fingerprint_template", "")) >= 64)

    def test_02_identify_by_scanner_slot(self):
        """Verify identify_fingerprint by hardware scanner slot resolves to correct member."""
        res = FingerprintService.identify_fingerprint(scanner_slot=1)
        self.assertIsNotNone(res)
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("name"), "JAY")
        self.assertEqual(res.get("member_id"), "MBR-0001")
        self.assertEqual(res.get("customer_id"), 1)
        self.assertEqual(res.get("status"), "ACTIVE")

    def test_03_identify_by_live_template(self):
        """Verify 1:N minutiae identification resolves to correct member."""
        enrolled = FingerprintService.get_enrolled_templates()
        jay = next(e for e in enrolled if e.get("customer_id") == 1)
        live_hex = jay.get("fingerprint_template")

        res = FingerprintService.identify_fingerprint(live_hex=live_hex)
        self.assertIsNotNone(res)
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("name"), "JAY")
        self.assertEqual(res.get("member_id"), "MBR-0001")
        self.assertTrue(res.get("confidence") >= 95)

    def test_04_verify_member_success_and_rejection(self):
        """Verify verify_member returns True for correct member and False for mismatch."""
        # Correct member
        success, info = FingerprintService.verify_member(member_id="MBR-0001", scanner_slot=1)
        self.assertTrue(success)
        self.assertEqual(info.get("name"), "JAY")

        # Wrong member
        success_wrong, err = FingerprintService.verify_member(member_id="MBR-0002", scanner_slot=1)
        self.assertFalse(success_wrong)
        self.assertIn("दुसऱ्या", err)

    def test_05_get_member_by_template_hash(self):
        """Verify get_member_by_template resolves member from exact SHA-256 hash."""
        enrolled = FingerprintService.get_enrolled_templates()
        jay = next(e for e in enrolled if e.get("customer_id") == 1)
        thash = jay.get("template_hash")
        self.assertTrue(len(thash) >= 16)

        member = FingerprintService.get_member_by_template(thash)
        self.assertIsNotNone(member)
        self.assertEqual(member.get("name"), "JAY")

    def test_06_re_enrollment_deduplication(self):
        """Verify that re-enrolling an existing member updates the template cleanly."""
        initial_templates = FingerprintService.get_enrolled_templates()
        jay_count_before = sum(1 for t in initial_templates if t.get("customer_id") == 1)

        # Re-enroll JAY with new slot 5
        sample_hex = initial_templates[0]["fingerprint_template"]
        res = FingerprintService.enroll_fingerprint(member_id=1, template_hex=sample_hex, scanner_slot=1)
        self.assertTrue(res.get("success"))

        after_templates = FingerprintService.get_enrolled_templates()
        jay_count_after = sum(1 for t in after_templates if t.get("customer_id") == 1)
        self.assertEqual(jay_count_before, jay_count_after, "Re-enrollment must not create duplicate records")

    def test_07_synchronization_and_diagnostics(self):
        """Verify synchronization audit and telemetry dictionary structure."""
        sync_res = FingerprintService.synchronize_scanner_and_db()
        self.assertIn("synced", sync_res)
        self.assertIn("db_count", sync_res)
        self.assertIn("status_message", sync_res)

        diag = FingerprintService.get_biometric_diagnostics()
        self.assertIn("current_member_id", diag)
        self.assertIn("scanner_template_id", diag)
        self.assertIn("database_template_id", diag)
        self.assertIn("template_hash", diag)
        self.assertIn("database_connected", diag)
        self.assertTrue(diag.get("database_connected"))


if __name__ == "__main__":
    unittest.main()
