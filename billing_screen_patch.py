"""
FingerPay  BillingScreen Integration Patch
=============================================
Shows exactly where and how to add the "Pay by Fingerprint" button
to the existing BillingScreen (ui/billing_screen.py).

Apply these changes manually, or use this file as a reference.

Changes needed in billing_screen.py
-------------------------------------
  1. Import: add serial + FingerprintPaymentDialog at the top
  2. __init__: open serial port and store it as self._serial
  3. _build_ui: add "🫆 Pay by Fingerprint" button in the payment section
  4. New method: _on_fingerprint_pay()  ← opens the dialog

IMPORTANT: Replace 'COM3' (Windows) or '/dev/ttyUSB0' (Linux/Mac)
           with your actual ESP32 serial port.
           Baud rate must match PC_BAUD in the .ino (115200).
"""

# ─── 1. Add these imports at the top of billing_screen.py ────────────────────

import serial                                                      # pip install pyserial
from PyQt5.QtWidgets import QDialog
from ui.fingerprint_payment_dialog import FingerprintPaymentDialog


# ─── 2. In BillingScreen.__init__, open the serial port ──────────────────────
#
# Add after `self.cart = []`:
#
#     self._serial = self._open_serial()
#
# And add this helper method to BillingScreen:

def _open_serial(self):
    """
    Open the ESP32 serial port.
    Returns a serial.Serial object, or None if the port is unavailable.
    Adjust PORT to match your system:
      Windows : 'COM3', 'COM4', …
      Linux   : '/dev/ttyUSB0', '/dev/ttyACM0', …
      macOS   : '/dev/cu.usbserial-…'
    """
    PORT = "COM5"          # ← CHANGE THIS
    BAUD = 115200

    try:
        s = serial.Serial(PORT, BAUD, timeout=15)
        print(f"[Serial] Connected to ESP32 on {PORT}")
        return s
    except serial.SerialException as exc:
        print(f"[Serial] WARNING: Could not open {PORT}: {exc}")
        return None


# ─── 3. In BillingScreen._build_ui, add the fingerprint button ───────────────
#
# Find the section that builds payment buttons (e.g. "Cash", "Card").
# After those buttons, add:
#
#     fp_btn = QPushButton("🫆  Pay by Fingerprint")
#     fp_btn.setObjectName("primaryBtn")
#     fp_btn.setFixedHeight(42)
#     fp_btn.setCursor(Qt.PointingHandCursor)
#     fp_btn.clicked.connect(self._on_fingerprint_pay)
#     <your_payment_layout>.addWidget(fp_btn)
#
# Example — if your payment row is called `pay_row`:
#
#     fp_btn = QPushButton("🫆  Pay by Fingerprint")
#     fp_btn.setObjectName("primaryBtn")
#     fp_btn.setFixedHeight(42)
#     fp_btn.setCursor(Qt.PointingHandCursor)
#     fp_btn.clicked.connect(self._on_fingerprint_pay)
#     pay_row.addWidget(fp_btn)


# ─── 4. Add this slot method to BillingScreen ─────────────────────────────────

def _on_fingerprint_pay(self):
    """
    Open the biometric payment dialog.
    On success, auto-fill the customer field and mark payment method.
    """
    # Guard: serial port must be open
    if not getattr(self, "_serial", None) or not self._serial.isOpen():
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.warning(
            self, "No Connection",
            "ESP32 serial port is not connected.\n"
            "Check your USB cable and port settings in billing_screen.py."
        )
        return

    # Guard: cart must have items
    if not self.cart:
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.information(
            self, "Empty Cart",
            "Please add items to the cart before processing payment."
        )
        return

    dlg = FingerprintPaymentDialog(
        serial_port  = self._serial,
        api_base_url = "http://127.0.0.1:5000",
        parent       = self,
    )

    if dlg.exec_() == QDialog.Accepted and dlg.matched_customer:
        customer = dlg.matched_customer

        # ── Optional: record the customer on the transaction ──────────────
        # If your billing screen / PaymentDialog supports a customer field:
        #   self.customer_name_input.setText(customer["name"])
        #   self.customer_mobile_input.setText(customer["mobile"])
        #
        # Or store for use when saving the transaction:
        self._fp_customer = customer

        # ── Show a brief success banner in the GUI ────────────────────────
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.information(
            self,
            "Biometric Payment Approved",
            f"✅  Welcome, {customer['name']}!\n\n"
            f"Mobile : {customer.get('mobile', '—')}\n"
            f"Bank   : {customer.get('bank_name', '—')}\n\n"
            "Fingerprint verified. Proceed to complete the transaction."
        )


# ─── 5. Full minimal standalone example (for testing without GUI) ─────────────

if __name__ == "__main__":
    """
    Standalone test that opens the dialog independently.
    Run:  python billing_screen_patch.py
    """
    import sys
    from PyQt5.QtWidgets import QApplication, QDialog

    app = QApplication(sys.argv)

    # ── Attempt to open real serial port ─────────────────────────────────
    try:
        ser = serial.Serial("COM3", 115200, timeout=15)
        print("Serial port opened.")
    except serial.SerialException:
        # Fallback: use a mock that always returns PAY:NOMATCH
        class _MockSerial:
            def write(self, _): pass
            def flush(self): pass
            def readline(self): return b"PAY:NOMATCH\n"
            def isOpen(self): return True
        ser = _MockSerial()
        print("Using mock serial (no ESP32 connected).")

    dlg = FingerprintPaymentDialog(
        serial_port  = ser,
        api_base_url = "http://127.0.0.1:5000",
    )
    result = dlg.exec_()

    if result == QDialog.Accepted:
        print("Payment accepted:", dlg.matched_customer)
    else:
        print("Payment cancelled.")

    sys.exit(0)
