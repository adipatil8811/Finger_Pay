#!/usr/bin/env python3
"""
FingerPay – Complete Member & Biometric Database Reset Script
=============================================================
Deletes all registered members, customer wallets, passbook entries,
biometric templates, audit logs, and transaction history.
Wipes hardware biometric templates stored on ESP32 / R307 scanner.
Resets customer auto-increment sequence to MBR-0001 (id=1).
Preserves admin/merchant/cashier accounts, products, and system settings.

Usage:
  python scripts/reset_all_members.py [--skip-sensor] [--port COM5]
"""

import os
import sys
import argparse

# Add project root to sys.path
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from database.db import reset_all_members_and_biometrics
from config.settings import DEFAULT_SERIAL_PORT



def main():
    parser = argparse.ArgumentParser(description="Reset all FingerPay members, wallets, and biometric records.")
    parser.add_argument("--port", type=str, default=DEFAULT_SERIAL_PORT, help="Serial port for biometric scanner (default: COM5)")
    parser.add_argument("--skip-sensor", action="store_true", help="Skip erasing hardware fingerprint scanner templates")
    parser.add_argument("--force", "-f", action="store_true", help="Execute without confirmation prompt")
    args = parser.parse_args()

    print("\n" + "=" * 70)
    print(" ⚠️  FINGERPAY COMPLETE MEMBER & BIOMETRIC DATABASE RESET")
    print("=" * 70)
    print(" This will permanently delete:")
    print("   • All registered members / customers")
    print("   • All customer wallet accounts and balances")
    print("   • All Janhit savings passbooks & account records")
    print("   • All stored fingerprint templates (Database & Hardware Sensor)")
    print("   • All member transaction histories & biometric audit logs")
    print("   • Customer auto-increment counter will be reset to MBR-0001 (id=1)")
    print("\n Preserved:")
    print("   • Admin / Cashier / Merchant accounts")
    print("   • Products & Inventory catalogue")
    print("   • Branch & Society institutional information")
    print("=" * 70 + "\n")

    if not args.force:
        confirm = input(" Are you sure you want to remove all registered members? (yes/no): ").strip().lower()
        if confirm not in ("yes", "y"):
            print("❌ Operation cancelled. No changes were made.\n")
            return

    print("\nExecuting full database and biometric purge...")
    res = reset_all_members_and_biometrics(
        serial_port=args.port,
        clear_sensor=not args.skip_sensor,
    )

    print("\n" + "-" * 70)
    print(f" ✅ {res['message']}")
    print(f"    • Members remaining:    {res['customers_count']}")
    print(f"    • Templates remaining:  {res['templates_count']}")
    print(f"    • Wallets remaining:    {res['wallets_count']}")
    print(f"    • Hardware Sensor Wipe: {res['sensor_result']['message']}")
    print("-" * 70)
    print("\n✨ The system is completely clean and ready for fresh member enrollment.\n")


if __name__ == "__main__":
    main()
