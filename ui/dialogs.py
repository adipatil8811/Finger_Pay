"""FingerPay - Dialogs
Fixes & New Features:
  1. Product table now refreshes after add/delete (conn.commit + load_products)
  2. Delete product uses barcode identifier with confirmation popup
  3. Real UPI QR code generated via qrcode library
  4. Ask mobile number after Payment Done
"""

import os
import sys
import io
import re
import random
from datetime import datetime

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QTableWidget, QTableWidgetItem,
    QHeaderView, QFileDialog, QMessageBox, QWidget,
    QGraphicsDropShadowEffect, QAbstractItemView, QDoubleSpinBox, QSpinBox
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread
from PyQt5.QtGui import QFont, QColor, QPixmap, QImage

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from database.db import save_transaction, get_product_by_barcode
from utils.helpers import generate_otp, verify_otp, send_otp_email, simulate_fingerprint_scan
from modules.invoice import generate_invoice

# ── UPI Config ────────────────────────────────────────────────────────────────
UPI_ID   = "gjay81409@okicici"
UPI_NAME = "FingerPay"


def build_upi_url(amount: float) -> str:
    return (
        f"upi://pay?pa={UPI_ID}"
        f"&pn={UPI_NAME}"
        f"&am={amount:.2f}"
        f"&cu=INR"
    )


def generate_qr_pixmap(upi_url: str, size: int = 220) -> "QPixmap":
    try:
        import qrcode
        from PIL import Image as PILImage

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=3,
        )
        qr.add_data(upi_url)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        buf.seek(0)
        qt_img = QImage()
        qt_img.loadFromData(buf.read())
        return QPixmap.fromImage(qt_img).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    except ImportError:
        pm = QPixmap(size, size)
        pm.fill(Qt.white)
        return pm





# ── Payment Dialog ────────────────────────────────────────────────────────────

class PaymentDialog(QDialog):
    def __init__(self, parent, cart, subtotal, total_gst, grand_total, current_user):
        super().__init__(parent)
        self.cart = cart
        self.subtotal = subtotal
        self.total_gst = total_gst
        self.grand_total = grand_total
        self.current_user = current_user
        self.selected_method = None
        self.setWindowTitle("Payment")
        self.setFixedSize(480, 560)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self):
        self.setStyleSheet("QDialog { background: #FAF8F5; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)

        h_lbl = QLabel("💳  पेमेंट पद्धत निवडा / Choose Payment Method")
        h_lbl.setStyleSheet("font-size: 17px; font-weight: 800; color: #7B1E1E;")
        v.addWidget(h_lbl)

        total_card = QFrame()
        total_card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7B1E1E, stop:1 #5E1414);
                border: 1.5px solid #D4AF37;
                border-radius: 12px;
            }
        """)
        tc = QVBoxLayout(total_card)
        tc.setContentsMargins(18, 14, 18, 14)
        tc.setSpacing(2)
        lbl = QLabel("एकूण देय रक्कम (Grand Total)")
        lbl.setStyleSheet("color: #F6E6B4; font-size: 11.5px; font-weight: 700;")
        amount = QLabel(f"₹{self.grand_total:,.2f}")
        amount.setStyleSheet("color: #FFFFFF; font-size: 32px; font-weight: 900;")
        items_lbl = QLabel(f"{sum(i['qty'] for i in self.cart)} वस्तू  ·  जीएसटी: ₹{self.total_gst:,.2f}")
        items_lbl.setStyleSheet("color: #E2E8F0; font-size: 11px;")
        tc.addWidget(lbl)
        tc.addWidget(amount)
        tc.addWidget(items_lbl)
        v.addWidget(total_card)

        methods_lbl = QLabel("उपलब्ध पेमेंट पर्याय:")
        methods_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #1F3A5F;")
        v.addWidget(methods_lbl)

        methods = [
            ("💵", "Cash",        "रोख रक्कम"),
            ("📱", "QR Code",     "UPI QR कोड"),
            ("🫆", "Fingerprint", "बायोमेट्रिक"),
        ]
        self.method_btns = {}
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        for icon, name, desc in methods:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setFixedHeight(80)
            btn.setStyleSheet("""
                QPushButton {
                    background: #FFFFFF;
                    border: 1.5px solid #CBD5E1;
                    border-radius: 10px;
                    color: #1F3A5F;
                    font-weight: 700;
                    font-size: 12.5px;
                }
                QPushButton:hover {
                    border-color: #7B1E1E;
                    background: #FFFDF9;
                }
                QPushButton:checked {
                    border: 2px solid #7B1E1E;
                    background: #FAF5E8;
                    color: #7B1E1E;
                }
            """)
            btn.setText(f"{icon}\n{name}\n{desc}")
            btn.clicked.connect(lambda checked, n=name: self._select_method(n))
            self.method_btns[name] = btn
            btn_row.addWidget(btn)
        v.addLayout(btn_row)
        v.addStretch()

        self.confirm_btn = QPushButton("पेमेंट पूर्ण करा / Confirm Payment →")
        self.confirm_btn.setFixedHeight(46)
        self.confirm_btn.setCursor(Qt.PointingHandCursor)
        self.confirm_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7B1E1E, stop:1 #9E2A2B);
                color: #FFFFFF;
                border: 1px solid #5E1414;
                border-radius: 8px;
                font-size: 14px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5E1414, stop:1 #7B1E1E);
            }
            QPushButton:disabled {
                background: #CBD5E1;
                color: #94A3B8;
                border-color: #CBD5E1;
            }
        """)
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.clicked.connect(self._confirm)
        v.addWidget(self.confirm_btn)

        cancel_btn = QPushButton("रद्द करा / Cancel")
        cancel_btn.setFixedHeight(36)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("QPushButton { background: transparent; color: #64748B; border: none; font-size: 13px; font-weight: 600; } QPushButton:hover { color: #DC2626; }")
        cancel_btn.clicked.connect(self.reject)
        v.addWidget(cancel_btn, alignment=Qt.AlignCenter)

    def _select_method(self, method: str):
        self.selected_method = method
        for name, btn in self.method_btns.items():
            btn.setChecked(name == method)
        self.confirm_btn.setEnabled(True)

    def _confirm(self):
        if self.selected_method == "Cash":
            self._finalize_payment("Cash")
        elif self.selected_method == "QR Code":
            dlg = QRDialog(self, self.grand_total)
            if dlg.exec_():
                self._finalize_payment("QR Code")
        elif self.selected_method == "Fingerprint":
            from ui.fingerprint_payment_dialog import FingerprintPaymentDialog
            from config.settings import DEFAULT_SERIAL_PORT, API_BASE_URL, MERCHANT_ID
            dlg = FingerprintPaymentDialog(
                serial_port  = getattr(self.parent(), "_serial", DEFAULT_SERIAL_PORT),
                api_base_url = API_BASE_URL,
                amount       = self.grand_total,
                merchant_id  = MERCHANT_ID,
                parent       = self,
            )
            if dlg.exec_() == QDialog.Accepted and dlg.payment_result:
                self.payment_result = dlg.payment_result
                self.accept()
            else:
                log.info("[PaymentDialog] Biometric authentication was not completed. Payment aborted.")
                return


    def _finalize_payment(self, method: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        txn_id = save_transaction(
            self.grand_total, method, now,
            self.current_user.get("username", ""),
            self.cart,
        )
        invoice_path = generate_invoice(
            txn_id, self.cart, self.subtotal,
            self.total_gst, self.grand_total, method,
            self.current_user.get("username", ""),
        )
        dlg = PaymentSuccessDialog(self, txn_id, self.grand_total, method, invoice_path)
        dlg.exec_()
        self.accept()


# ── QR Dialog (Feature 3: Real UPI QR) ───────────────────────────────────────

class QRDialog(QDialog):
    def __init__(self, parent, amount: float = 0.0):
        super().__init__(parent)
        self.amount = amount
        self.setWindowTitle("QR Payment")
        self.setFixedSize(380, 500)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 30, 30, 30)
        v.setSpacing(14)

        lbl = QLabel("📱  Scan QR to Pay")
        lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(lbl)

        amt_lbl = QLabel(f"₹{self.amount:.2f}")
        amt_lbl.setAlignment(Qt.AlignCenter)
        amt_lbl.setStyleSheet(
            "font-size: 26px; font-weight: 800; color: #38a169; "
            "background: #f0fff4; border-radius: 8px; padding: 6px 18px;"
        )
        v.addWidget(amt_lbl)

        # Generate real UPI QR
        upi_url = build_upi_url(self.amount)
        qr_pix  = generate_qr_pixmap(upi_url, size=220)

        qr_lbl = QLabel()
        qr_lbl.setPixmap(qr_pix)
        qr_lbl.setAlignment(Qt.AlignCenter)
        qr_lbl.setStyleSheet(
            "background: white; border: 3px solid #1a1a2e; border-radius: 8px; padding: 6px;"
        )
        v.addWidget(qr_lbl, alignment=Qt.AlignCenter)

        upi_lbl = QLabel(f"UPI: {UPI_ID}")
        upi_lbl.setAlignment(Qt.AlignCenter)
        upi_lbl.setStyleSheet("color: #4a5568; font-size: 11px; font-family: monospace;")
        v.addWidget(upi_lbl)

        hint = QLabel("Scan & Pay using any UPI app\nPaytm · GPay · PhonePe · BHIM")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("color: #718096; font-size: 12px;")
        v.addWidget(hint)

        v.addStretch()

        paid_btn = QPushButton("✅  Payment Done")
        paid_btn.setFixedHeight(44)
        paid_btn.setCursor(Qt.PointingHandCursor)
        paid_btn.setStyleSheet("""
            QPushButton { background: #38a169; color: white; border: none;
                          border-radius: 8px; font-weight: 700; font-size: 14px; }
            QPushButton:hover { background: #2f855a; }
        """)
        paid_btn.clicked.connect(self.accept)
        v.addWidget(paid_btn)





# ── Fingerprint Dialog ────────────────────────────────────────────────────────

class FingerprintDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Fingerprint Authentication")
        self.setFixedSize(360, 380)
        self.setModal(True)
        self._scanning = False
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 30, 30, 30)
        v.setSpacing(16)

        lbl = QLabel("🫆  Fingerprint Authentication")
        lbl.setStyleSheet("font-size: 17px; font-weight: 700; color: #1a1a2e;")
        lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(lbl)

        self.fp_frame = QFrame()
        self.fp_frame.setFixedSize(140, 140)
        self.fp_frame.setStyleSheet("QFrame { background: #ebf8ff; border: 3px solid #3182ce; border-radius: 70px; }")
        self.fp_lbl = QLabel("🫆")
        self.fp_lbl.setAlignment(Qt.AlignCenter)
        self.fp_lbl.setStyleSheet("font-size: 56px; background: transparent;")
        fl = QVBoxLayout(self.fp_frame)
        fl.addWidget(self.fp_lbl)
        v.addWidget(self.fp_frame, alignment=Qt.AlignCenter)

        self.status_lbl = QLabel("Place finger on scanner")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setStyleSheet("color: #718096; font-size: 13px;")
        v.addWidget(self.status_lbl)
        v.addStretch()

        self.scan_btn = QPushButton("🫆  Scan Fingerprint")
        self.scan_btn.setFixedHeight(44)
        self.scan_btn.setCursor(Qt.PointingHandCursor)
        self.scan_btn.setStyleSheet("""
            QPushButton { background: #3182ce; color: white; border: none;
                          border-radius: 8px; font-weight: 700; font-size: 14px; }
            QPushButton:hover { background: #2b6cb0; }
        """)
        self.scan_btn.clicked.connect(self._start_scan)
        v.addWidget(self.scan_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("background: transparent; color: #718096; border: none; font-size: 13px;")
        cancel_btn.clicked.connect(self.reject)
        v.addWidget(cancel_btn, alignment=Qt.AlignCenter)

    def _start_scan(self):
        if self._scanning:
            return
        self._scanning = True
        self.scan_btn.setEnabled(False)
        self.status_lbl.setText("Scanning...")
        self.fp_frame.setStyleSheet("QFrame { background: #fefce8; border: 3px solid #d69e2e; border-radius: 70px; }")
        QTimer.singleShot(1800, self._process_result)

    def _process_result(self):
        success = simulate_fingerprint_scan()
        if success:
            self.fp_frame.setStyleSheet("QFrame { background: #f0fff4; border: 3px solid #38a169; border-radius: 70px; }")
            self.status_lbl.setText("✅ Authentication Successful!")
            self.status_lbl.setStyleSheet("color: #38a169; font-size: 14px; font-weight: 600;")
            QTimer.singleShot(900, self.accept)
        else:
            self.fp_frame.setStyleSheet("QFrame { background: #fff5f5; border: 3px solid #e53e3e; border-radius: 70px; }")
            self.status_lbl.setText("❌ Authentication Failed")
            self.status_lbl.setStyleSheet("color: #e53e3e; font-size: 14px; font-weight: 600;")
            QTimer.singleShot(900, self._offer_otp)

    def _offer_otp(self):
        reply = QMessageBox.question(
            self, "Fingerprint Failed",
            "Fingerprint authentication failed.\nWould you like to use OTP instead?",
            QMessageBox.Yes | QMessageBox.No,
        )
        self.done(2) if reply == QMessageBox.Yes else self.reject()


# ── OTP Dialog ────────────────────────────────────────────────────────────────

class OTPDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("OTP Verification")
        self.setFixedSize(360, 320)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 30, 30, 30)
        v.setSpacing(16)

        lbl = QLabel("🔐  OTP Verification")
        lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(lbl)

        info = QLabel("An OTP has been sent.\nEnter the 6-digit code below:")
        info.setAlignment(Qt.AlignCenter)
        info.setStyleSheet("color: #718096; font-size: 12px;")
        v.addWidget(info)

        self.otp_input = QLineEdit()
        self.otp_input.setPlaceholderText("Enter 6-digit OTP")
        self.otp_input.setMaxLength(6)
        self.otp_input.setFixedHeight(52)
        self.otp_input.setAlignment(Qt.AlignCenter)
        self.otp_input.setStyleSheet("""
            QLineEdit { background: #f7fafc; border: 2px solid #e2e8f0;
                        border-radius: 10px; font-size: 22px; font-weight: 700;
                        letter-spacing: 8px; color: #1a1a2e; }
            QLineEdit:focus { border-color: #3182ce; }
        """)
        v.addWidget(self.otp_input)

        self.error_lbl = QLabel("")
        self.error_lbl.setAlignment(Qt.AlignCenter)
        self.error_lbl.setStyleSheet("color: #e53e3e; font-size: 12px;")
        self.error_lbl.hide()
        v.addWidget(self.error_lbl)
        v.addStretch()

        verify_btn = QPushButton("✅  Verify OTP")
        verify_btn.setFixedHeight(44)
        verify_btn.setCursor(Qt.PointingHandCursor)
        verify_btn.setStyleSheet("""
            QPushButton { background: #1a1a2e; color: white; border: none;
                          border-radius: 8px; font-weight: 700; font-size: 14px; }
            QPushButton:hover { background: #0f3460; }
        """)
        verify_btn.clicked.connect(self._verify)
        v.addWidget(verify_btn)
        self.otp_input.returnPressed.connect(self._verify)

    def _verify(self):
        entered = self.otp_input.text().strip()
        if verify_otp(entered, "payment"):
            self.accept()
        else:
            self.error_lbl.setText("❌  Invalid OTP. Please try again.")
            self.error_lbl.show()
            self.otp_input.clear()


# ── Payment Success Dialog ──────────────────────────────────────────

class PaymentSuccessDialog(QDialog):
    def __init__(self, parent, txn_id, amount, method, invoice_path):
        super().__init__(parent)
        self.invoice_path = invoice_path
        self.setWindowTitle("Payment Successful")
        self.setFixedSize(400, 400)
        self.setModal(True)
        self._build_ui(txn_id, amount, method)

    def _build_ui(self, txn_id, amount, method):
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 30, 30, 30)
        v.setSpacing(14)
        v.setAlignment(Qt.AlignCenter)

        tick = QLabel("✅")
        tick.setStyleSheet("font-size: 60px;")
        tick.setAlignment(Qt.AlignCenter)
        v.addWidget(tick)

        title = QLabel("Payment Successful!")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #38a169;")
        title.setAlignment(Qt.AlignCenter)
        v.addWidget(title)

        info = QLabel(f"₹{amount:.2f}  ·  {method}\nTransaction #{txn_id:05d}")
        info.setAlignment(Qt.AlignCenter)
        info.setStyleSheet("color: #718096; font-size: 13px;")
        v.addWidget(info)

        v.addStretch()

        view_btn = QPushButton("🧾  View Invoice")
        view_btn.setFixedHeight(44)
        view_btn.setCursor(Qt.PointingHandCursor)
        view_btn.setStyleSheet("""
            QPushButton { background: #3182ce; color: white; border: none;
                          border-radius: 8px; font-weight: 700; font-size: 14px; }
            QPushButton:hover { background: #2b6cb0; }
        """)
        view_btn.clicked.connect(self._open_invoice)
        v.addWidget(view_btn)

        done_btn = QPushButton("Done")
        done_btn.setFixedHeight(38)
        done_btn.setCursor(Qt.PointingHandCursor)
        done_btn.setStyleSheet("background: transparent; color: #718096; border: none; font-size: 13px;")
        done_btn.clicked.connect(self.accept)
        v.addWidget(done_btn, alignment=Qt.AlignCenter)

    def _open_invoice(self):
        import subprocess, platform
        try:
            if platform.system() == "Windows":
                os.startfile(self.invoice_path)
            elif platform.system() == "Darwin":
                subprocess.run(["open", self.invoice_path])
            else:
                subprocess.run(["xdg-open", self.invoice_path])
        except Exception:
            QMessageBox.information(self, "Invoice", f"Invoice saved at:\n{self.invoice_path}")


# ── Add Product Dialog ────────────────────────────────────────────────────────

class AddProductDialog(QDialog):
    def __init__(self, parent, barcode="", name="", prefilled=False):
        super().__init__(parent)
        self.setWindowTitle("Add Product")
        self.setFixedSize(400, 340)
        self.setModal(True)
        self._prefilled = prefilled
        self._init_barcode = barcode
        self._init_name = name
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(12)

        title = QLabel("➕  Add Product")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        v.addWidget(title)

        def field(label, widget):
            lbl = QLabel(label)
            lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #4a5568;")
            v.addWidget(lbl)
            v.addWidget(widget)

        self.barcode_input = QLineEdit(self._init_barcode)
        self.barcode_input.setPlaceholderText("Barcode")
        self.barcode_input.setFixedHeight(38)

        self.name_input = QLineEdit(self._init_name)
        self.name_input.setPlaceholderText("Product name")
        self.name_input.setFixedHeight(38)

        self.price_input = QDoubleSpinBox()
        self.price_input.setRange(0, 100000)
        self.price_input.setDecimals(2)
        self.price_input.setPrefix("₹ ")
        self.price_input.setFixedHeight(38)
        if self._prefilled:
            lbl = QLabel("⚠  Price not found in API. Please enter price:")
            lbl.setStyleSheet("color: #d69e2e; font-size: 12px;")
            v.addWidget(lbl)

        self.gst_input = QDoubleSpinBox()
        self.gst_input.setRange(0, 28)
        self.gst_input.setDecimals(1)
        self.gst_input.setSuffix("%")
        self.gst_input.setValue(5.0)
        self.gst_input.setFixedHeight(38)

        field("Barcode",      self.barcode_input)
        field("Product Name", self.name_input)
        field("Price (MRP)",  self.price_input)
        field("GST Rate",     self.gst_input)
        v.addStretch()

        row = QHBoxLayout()
        row.setSpacing(10)
        save_btn = QPushButton("💾  जतन करा / Save & Add")
        save_btn.setFixedHeight(42)
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7B1E1E, stop:1 #9E2A2B);
                color: #FFFFFF;
                border: 1px solid #5E1414;
                border-radius: 8px;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5E1414, stop:1 #7B1E1E);
            }
        """)
        save_btn.clicked.connect(self._save)

        cancel_btn = QPushButton("रद्द करा / Cancel")
        cancel_btn.setFixedHeight(42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("QPushButton { background: #FFFFFF; color: #64748B; border: 1.5px solid #CBD5E1; border-radius: 8px; font-weight: 600; font-size: 13px; } QPushButton:hover { background: #F1F5F9; color: #1E293B; }")
        cancel_btn.clicked.connect(self.reject)
        row.addWidget(cancel_btn)
        row.addWidget(save_btn)
        v.addLayout(row)

    def _save(self):
        if not self.name_input.text().strip():
            QMessageBox.warning(self, "Validation", "Product name is required.")
            return
        if self.price_input.value() <= 0:
            QMessageBox.warning(self, "Validation", "Please enter a valid price.")
            return
        self.accept()

    def get_product(self) -> dict:
        return {
            "barcode": self.barcode_input.text().strip() or self.name_input.text().strip(),
            "name":    self.name_input.text().strip(),
            "price":   self.price_input.value(),
            "gst":     self.gst_input.value(),
        }


# ── Product Search Dialog ─────────────────────────────────────────────────────

class ProductSearchDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("वस्तू शोधा / Search Products")
        self.setFixedSize(540, 480)
        self.setModal(True)
        self.setStyleSheet("QDialog { background: #FAF8F5; }")
        self._selected = None
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)

        title = QLabel("🔍  वस्तू शोधा / Search Products")
        title.setStyleSheet("font-size: 17px; font-weight: 800; color: #7B1E1E;")
        v.addWidget(title)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("बारकोड किंवा वस्तूचे नाव टाका...")
        self.search_input.setFixedHeight(42)
        self.search_input.textChanged.connect(self._do_search)
        v.addWidget(self.search_input)

        self.results_table = QTableWidget(0, 4)
        self.results_table.setHorizontalHeaderLabels(["बारकोड (Barcode)", "वस्तूचे नाव (Product)", "किंमत (Price)", "जीएसटी (GST)"])
        self.results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.results_table.verticalHeader().setVisible(False)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.doubleClicked.connect(self._select_row)
        v.addWidget(self.results_table, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        add_btn = QPushButton("➕  निवडलेली वस्तू जोडा / Add Selected")
        add_btn.setFixedHeight(42)
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7B1E1E, stop:1 #9E2A2B);
                color: #FFFFFF;
                border: 1px solid #5E1414;
                border-radius: 8px;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5E1414, stop:1 #7B1E1E);
            }
        """)
        add_btn.clicked.connect(self._select_row)
        cancel_btn = QPushButton("बंद करा / Close")
        cancel_btn.setFixedHeight(42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("background: #FFFFFF; color: #64748B; border: 1.5px solid #CBD5E1; border-radius: 8px; font-weight: 600; font-size: 13px;")
        cancel_btn.clicked.connect(self.reject)
        row.addWidget(cancel_btn)
        row.addWidget(add_btn)
        v.addLayout(row)
        self._do_search("")

    def _do_search(self, query: str):
        from database.db import search_products, get_all_products
        products = search_products(query) if query else get_all_products()[:50]
        self.results_table.setRowCount(0)
        self._products = products
        for p in products:
            r = self.results_table.rowCount()
            self.results_table.insertRow(r)
            for col, val in enumerate([p["barcode"], p["name"], f"₹{p['price']:.2f}", f"{p['gst']}%"]):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignCenter if col != 1 else Qt.AlignVCenter | Qt.AlignLeft)
                self.results_table.setItem(r, col, item)

    def _select_row(self):
        rows = self.results_table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx < len(self._products):
            self._selected = self._products[idx]
            self.accept()

    def get_selected(self):
        return self._selected

    def get_selected_product(self):
        return self._selected


# ── Camera Scan Dialog ────────────────────────────────────────────────────────

class CameraScanDialog(QDialog):
    barcode_scanned = pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Camera Barcode Scanner")
        self.setFixedSize(520, 460)
        self.setModal(True)
        self._scanner_thread = None
        self._scanned_barcode = ""
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 20, 20, 20)
        v.setSpacing(12)

        title = QLabel("📷  Camera Scanner")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        v.addWidget(title)

        self.camera_lbl = QLabel()
        self.camera_lbl.setFixedSize(480, 340)
        self.camera_lbl.setAlignment(Qt.AlignCenter)
        self.camera_lbl.setStyleSheet("QLabel { background: #1a1a2e; border-radius: 10px; color: #a0aec0; font-size: 14px; }")
        self.camera_lbl.setText("📷\n\nCamera feed will appear here\nClick 'Start Camera' to begin")
        v.addWidget(self.camera_lbl)

        row = QHBoxLayout()
        self.start_btn = QPushButton("▶  Start Camera")
        self.start_btn.setFixedHeight(42)
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setStyleSheet("QPushButton { background: #38a169; color: white; border: none; border-radius: 8px; font-weight: 700; } QPushButton:hover { background: #2f855a; }")
        self.start_btn.clicked.connect(self._start_camera)
        stop_btn = QPushButton("⏹  Stop & Close")
        stop_btn.setFixedHeight(42)
        stop_btn.setCursor(Qt.PointingHandCursor)
        stop_btn.setStyleSheet("QPushButton { background: #e53e3e; color: white; border: none; border-radius: 8px; font-weight: 700; } QPushButton:hover { background: #c53030; }")
        stop_btn.clicked.connect(self._stop_and_close)
        row.addWidget(self.start_btn)
        row.addWidget(stop_btn)
        v.addLayout(row)

    def _start_camera(self):
        from modules.scanner import BarcodeScannerThread
        self.start_btn.setEnabled(False)
        self._scanner_thread = BarcodeScannerThread(0)
        self._scanner_thread.frame_ready.connect(self._update_frame)
        self._scanner_thread.barcode_detected.connect(self._on_barcode)
        self._scanner_thread.error_occurred.connect(self._on_error)
        self._scanner_thread.start()

    def _update_frame(self, jpeg_bytes: bytes):
        img = QImage.fromData(jpeg_bytes, "JPG")
        pix = QPixmap.fromImage(img).scaled(self.camera_lbl.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.camera_lbl.setPixmap(pix)

    def _on_barcode(self, barcode: str):
        self._scanned_barcode = barcode
        if self._scanner_thread:
            self._scanner_thread.stop()
        self.barcode_scanned.emit(barcode)
        self.accept()

    def get_barcode(self):
        return self._scanned_barcode

    def _on_error(self, msg: str):
        self.camera_lbl.setText(f"⚠\n\n{msg}")

    def _stop_and_close(self):
        if self._scanner_thread and self._scanner_thread.isRunning():
            self._scanner_thread.stop()
        self.reject()

    def closeEvent(self, event):
        if self._scanner_thread and self._scanner_thread.isRunning():
            self._scanner_thread.stop()
        super().closeEvent(event)


# ── Aliases ───────────────────────────────────────────────────────────────────
SearchProductDialog = ProductSearchDialog
CameraScannerDialog = CameraScanDialog

