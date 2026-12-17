"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Member POS Billing & Counter Operations Terminal
"""

import sys
import logging
import time
from datetime import datetime
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame, QMessageBox, QAbstractItemView, QSpinBox, QSizePolicy
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QColor

sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.dirname(__file__)))

from database.db import get_product_by_barcode, search_products
from utils.helpers import fetch_product_from_api
from ui.dialogs import AddProductDialog, PaymentDialog

import serial
from PyQt5.QtWidgets import QDialog
from ui.fingerprint_payment_dialog import FingerprintPaymentDialog
from modules.razorpay_client   import RazorpayClient
from modules.razorpay_checkout import RazorpayCheckoutDialog
from config.settings import MERCHANT_ID, API_BASE_URL

log = logging.getLogger("fingerpay.billing")

_rz_client = RazorpayClient()


class BillingScreen(QWidget):
    """Janhit Member POS & Counter Billing Screen."""

    def __init__(self, current_user: dict):
        super().__init__()
        self.current_user = current_user
        self.cart = []  # list of dicts: barcode, name, qty, price, gst
        self._serial = self._open_serial()
        self._build_ui()

    def _open_serial(self):
        PORT = "COM5"
        BAUD = 115200
        try:
            import serial
            s = serial.Serial(PORT, BAUD, timeout=15)
            print(f"[Serial] Connected to ESP32 on {PORT}")
            return s
        except Exception as exc:
            print(f"[Serial] WARNING: Could not open {PORT}: {exc}")
            import time
            import logging
            _mock_log = logging.getLogger("fingerpay.mockserial")

            class MockSerial:
                """
                Command-aware mock serial port used when no ESP32 is connected.
                Simulates the exact responses the FingerprintPaymentWorker expects:
                  PING              → PONG
                  CMD:START_SCAN    → OK:SENSOR_READY
                  CMD:SCAN          → PAY:MATCH:1:99   (enrolled member in slot 1)
                  (anything else)   → (no response / empty)
                """
                def __init__(self):
                    self.timeout = 15
                    self._last_cmd = b""
                    self._response_queue = []
                    self.is_open = True
                    _mock_log.info("[MockSerial] Initialized — no real ESP32 detected on COM5")

                def isOpen(self):
                    return self.is_open

                def open(self):
                    self.is_open = True

                def close(self):
                    self.is_open = False

                def write(self, data: bytes):
                    """Record the command so readline() can return the right response."""
                    self._last_cmd = data.strip()
                    cmd_str = self._last_cmd.decode("utf-8", errors="ignore")
                    _mock_log.debug("[MockSerial] ← WRITE: %s", cmd_str)

                    # Pre-queue the appropriate response
                    if b"PING" in self._last_cmd:
                        self._response_queue.append(b"PONG\n")
                    elif b"CMD:START_SCAN" in self._last_cmd:
                        self._response_queue.append(b"OK:SENSOR_READY\n")
                    elif b"CMD:SCAN" in self._last_cmd:
                        # Simulate ~1 second finger placement delay before match
                        time.sleep(1.0)
                        self._response_queue.append(b"PAY:MATCH:1:99\n")
                    # CMD:MATCH_TEMPLATE and others → no response (timeout path)

                def flush(self):
                    pass

                def readline(self) -> bytes:
                    """Return the next queued response, or empty bytes after a short wait."""
                    if self._response_queue:
                        resp = self._response_queue.pop(0)
                        _mock_log.debug(
                            "[MockSerial] → READ: %s",
                            resp.decode("utf-8", errors="ignore").strip(),
                        )
                        return resp
                    # No response queued → simulate timeout (empty read)
                    time.sleep(0.05)
                    return b""

                def reset_input_buffer(self):
                    self._response_queue.clear()

                def reset_output_buffer(self):
                    pass


            print("[Serial] Using MockSerial for testing.")
            return MockSerial()

    def suspend_serial(self):
        try:
            if hasattr(self, '_serial') and self._serial:
                self._serial.close()
        except Exception as e:
            print(f"[Serial] Error closing serial: {e}")

    def resume_serial(self):
        try:
            if hasattr(self, '_serial') and self._serial:
                if not getattr(self._serial, 'is_open', False):
                    import serial
                    self._serial = serial.Serial("COM5", 115200, timeout=15)
        except Exception as e:
            print(f"[Serial] Error opening serial: {e}")

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(16)

        # ── Left: Scan + Cart ─────────────────────────────────────────────────
        left = QWidget()
        left.setObjectName("card")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(18, 16, 18, 16)
        lv.setSpacing(12)

        # Title row
        title_row = QHBoxLayout()
        title = QLabel("🛒  बिलिंग व सभासद व्यवहार काउंटर / Counter POS")
        title.setObjectName("headerTitle")
        title_row.addWidget(title)
        title_row.addStretch()

        clear_btn = QPushButton("🗑  सर्व साफ करा / Clear Cart")
        clear_btn.setObjectName("dangerBtn")
        clear_btn.setFixedHeight(36)
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._clear_cart)
        title_row.addWidget(clear_btn)
        lv.addLayout(title_row)

        # Barcode scan row
        scan_lbl = QLabel("वस्तू / बारकोड शोधा (Barcode or Product Search)")
        scan_lbl.setStyleSheet("font-weight: 700; color: #1F3A5F; font-size: 12px;")
        lv.addWidget(scan_lbl)

        scan_row = QHBoxLayout()
        scan_row.setSpacing(8)
        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("बारकोड स्कॅन करा किंवा वस्तूचे नाव टाका...")
        self.barcode_input.setFixedHeight(42)
        self.barcode_input.returnPressed.connect(self._on_barcode_entered)

        scan_btn = QPushButton("➕ जोडा / Add")
        scan_btn.setObjectName("primaryBtn")
        scan_btn.setFixedHeight(42)
        scan_btn.setCursor(Qt.PointingHandCursor)
        scan_btn.clicked.connect(self._on_barcode_entered)

        search_btn = QPushButton("🔍 शोधा / Search")
        search_btn.setObjectName("secondaryBtn")
        search_btn.setFixedHeight(42)
        search_btn.setCursor(Qt.PointingHandCursor)
        search_btn.clicked.connect(self._open_search)

        scan_row.addWidget(self.barcode_input, 1)
        scan_row.addWidget(scan_btn)
        scan_row.addWidget(search_btn)
        lv.addLayout(scan_row)

        # Camera scan button
        camera_btn = QPushButton("📷  कॅमेरा स्कॅनर सुरू करा / Start Camera Scan")
        camera_btn.setObjectName("navyBtn")
        camera_btn.setFixedHeight(42)
        camera_btn.setCursor(Qt.PointingHandCursor)
        camera_btn.clicked.connect(self._open_camera_scan)
        lv.addWidget(camera_btn)

        # Cart table (Passbook styling with proportional columns)
        self.cart_table = QTableWidget(0, 6)
        self.cart_table.setHorizontalHeaderLabels([
            "वस्तू / तपशील (Product)", "नग (Qty)", "दर (Price)",
            "जीएसटी % (GST%)", "कर रक्कम (GST Amt)", "एकूण (Total)"
        ])
        self.cart_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.cart_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.cart_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.cart_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.cart_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.cart_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.cart_table.setColumnWidth(1, 65)
        self.cart_table.setColumnWidth(2, 90)
        self.cart_table.setColumnWidth(3, 75)
        self.cart_table.setColumnWidth(4, 90)
        self.cart_table.setColumnWidth(5, 105)
        self.cart_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cart_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setMinimumHeight(300)
        lv.addWidget(self.cart_table, 1)

        # Action buttons
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        add_manual_btn = QPushButton("✏  मॅन्युअल वस्तू जोडा / Add Custom")
        add_manual_btn.setObjectName("secondaryBtn")
        add_manual_btn.setFixedHeight(36)
        add_manual_btn.setCursor(Qt.PointingHandCursor)
        add_manual_btn.clicked.connect(self._add_custom_product)

        remove_btn = QPushButton("➖  वगळा / Remove Selected")
        remove_btn.setObjectName("dangerBtn")
        remove_btn.setFixedHeight(36)
        remove_btn.setCursor(Qt.PointingHandCursor)
        remove_btn.clicked.connect(self._remove_selected)

        action_row.addWidget(add_manual_btn)
        action_row.addWidget(remove_btn)
        action_row.addStretch()
        lv.addLayout(action_row)

        # ── Right: Totals + Payment ───────────────────────────────────────────
        right = QWidget()
        right.setObjectName("card")
        right.setFixedWidth(330)
        rv = QVBoxLayout(right)
        rv.setContentsMargins(18, 16, 18, 16)
        rv.setSpacing(12)

        summary_title = QLabel("💰 व्यवहार सारांश / Summary")
        summary_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #7B1E1E;")
        rv.addWidget(summary_title)

        # Summary rows
        self.subtotal_lbl = self._summary_row(rv, "उपएकूण / Subtotal:", "₹0.00")
        self.gst_lbl = self._summary_row(rv, "एकूण जीएसटी / Total GST:", "₹0.00")

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background: #E2D8C0; margin: 4px 0;")
        sep.setFixedHeight(1)
        rv.addWidget(sep)

        # Grand total
        gt_box = QFrame()
        gt_box.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFDF9, stop:1 #FAF5E8);
            border: 1.5px solid #D4AF37;
            border-radius: 10px;
            padding: 10px;
        """)
        gt_layout = QVBoxLayout(gt_box)
        gt_layout.setSpacing(2)
        gt_layout.setContentsMargins(8, 6, 8, 6)

        gt_title = QLabel("एकूण देय रक्कम (GRAND TOTAL)")
        gt_title.setStyleSheet("font-size: 11px; font-weight: 800; color: #7B1E1E;")
        self.grand_total_lbl = QLabel("₹0.00")
        self.grand_total_lbl.setStyleSheet("font-size: 30px; font-weight: 900; color: #047857;")
        self.grand_total_lbl.setAlignment(Qt.AlignRight)

        gt_layout.addWidget(gt_title)
        gt_layout.addWidget(self.grand_total_lbl)
        rv.addWidget(gt_box)

        rv.addStretch()

        # Item count badge
        self.item_count_lbl = QLabel("0 वस्तू जोडल्या आहेत / 0 items in cart")
        self.item_count_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748B;")
        self.item_count_lbl.setAlignment(Qt.AlignCenter)
        rv.addWidget(self.item_count_lbl)

        # Biometric Fingerprint Pay Button (PRIMARY)
        fp_btn = QPushButton("🫆बायोमेट्रिक पेमेंट करा\nPay via Fingerprint Wallet")
        fp_btn.setObjectName("paymentBtn")
        fp_btn.setFixedHeight(90)
        fp_btn.setCursor(Qt.PointingHandCursor)
        fp_btn.clicked.connect(self._on_fingerprint_pay)
        rv.addWidget(fp_btn)

        # Cash / Secondary Pay Button
        cash_btn = QPushButton("💵 रोख रक्कम स्वीकारा / Cash Payment")
        cash_btn.setObjectName("navyBtn")
        cash_btn.setFixedHeight(60)
        cash_btn.setCursor(Qt.PointingHandCursor)
        cash_btn.clicked.connect(self._proceed_to_payment)
        rv.addWidget(cash_btn)

        layout.addWidget(left, 1)
        layout.addWidget(right)

    def _summary_row(self, layout, label, default):
        row = QHBoxLayout()
        k = QLabel(label)
        k.setStyleSheet("color: #4A5568; font-weight: 600; font-size: 12px;")
        val = QLabel(default)
        val.setAlignment(Qt.AlignRight)
        val.setStyleSheet("font-size: 13px; font-weight: 700; color: #1F3A5F;")
        row.addWidget(k)
        row.addWidget(val, 1)
        layout.addLayout(row)
        return val

    # ── Cart Logic ────────────────────────────────────────────────────────────

    def _on_barcode_entered(self):
        barcode = self.barcode_input.text().strip()
        if not barcode:
            return
        self._lookup_and_add(barcode)
        self.barcode_input.clear()

    def _lookup_and_add(self, barcode: str):
        product = get_product_by_barcode(barcode)

        if not product:
            product = fetch_product_from_api(barcode)
            if product and product.get("from_api"):
                dlg = AddProductDialog(
                    self,
                    barcode=barcode,
                    name=product.get("name", ""),
                    prefilled=True,
                )
                if dlg.exec_():
                    product = dlg.get_product()
                    from database.db import save_custom_product
                    save_custom_product(
                        product["barcode"],
                        product["name"],
                        product["price"],
                        product.get("gst", 18.0),
                    )
            else:
                dlg = AddProductDialog(self, barcode=barcode)
                if dlg.exec_():
                    product = dlg.get_product()
                    from database.db import save_custom_product
                    save_custom_product(
                        product["barcode"],
                        product["name"],
                        product["price"],
                        product.get("gst", 18.0),
                    )
                else:
                    return

        if product:
            self._add_to_cart(product)

    def _add_to_cart(self, product: dict):
        for item in self.cart:
            if item["barcode"] == product["barcode"]:
                item["qty"] += 1
                self._refresh_table()
                self._update_totals()
                return

        self.cart.append({
            "barcode": product["barcode"],
            "name":    product["name"],
            "qty":     1,
            "price":   float(product["price"]),
            "gst":     float(product.get("gst", 18.0)),
        })
        self._refresh_table()
        self._update_totals()

    def _refresh_table(self):
        self.cart_table.setRowCount(0)
        for row, item in enumerate(self.cart):
            self.cart_table.insertRow(row)

            # Name
            name_item = QTableWidgetItem(f" {item['name']}")
            name_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            self.cart_table.setItem(row, 0, name_item)

            # Qty spinbox
            spin = QSpinBox()
            spin.setRange(1, 999)
            spin.setValue(item["qty"])
            spin.setFixedHeight(50)
            spin.setAlignment(Qt.AlignCenter)
            spin.valueChanged.connect(lambda val, r=row: self._on_qty_changed(r, val))
            self.cart_table.setCellWidget(row, 1, spin)

            # Price
            price_item = QTableWidgetItem(f"₹{item['price']:.2f}")
            price_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)
            self.cart_table.setItem(row, 2, price_item)

            # GST %
            gst_pct_item = QTableWidgetItem(f"{item['gst']:.0f}%")
            gst_pct_item.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 3, gst_pct_item)

            # GST Amt
            gst_amt = (item["price"] * item["qty"]) * (item["gst"] / 100)
            gst_item = QTableWidgetItem(f"₹{gst_amt:.2f}")
            gst_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)
            self.cart_table.setItem(row, 4, gst_item)

            # Total
            line_total = (item["price"] * item["qty"]) + gst_amt
            total_item = QTableWidgetItem(f"₹{line_total:,.2f}")
            total_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)
            total_item.setForeground(QColor("#047857"))
            font = total_item.font()
            font.setBold(True)
            total_item.setFont(font)
            self.cart_table.setItem(row, 5, total_item)

    def _on_qty_changed(self, row: int, val: int):
        if row < len(self.cart):
            self.cart[row]["qty"] = val
            item = self.cart[row]
            gst_amt = (item["price"] * val) * (item["gst"] / 100)
            line_total = (item["price"] * val) + gst_amt
            
            gst_item = QTableWidgetItem(f"₹{gst_amt:,.2f}")
            gst_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)
            self.cart_table.setItem(row, 4, gst_item)

            tot_item = QTableWidgetItem(f"₹{line_total:,.2f}")
            tot_item.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)
            tot_item.setForeground(QColor("#047857"))
            f = tot_item.font()
            f.setBold(True)
            tot_item.setFont(f)
            self.cart_table.setItem(row, 5, tot_item)

            self._update_totals()

    def _update_totals(self):
        subtotal = sum(i["price"] * i["qty"] for i in self.cart)
        total_gst = sum((i["price"] * i["qty"]) * (i["gst"] / 100) for i in self.cart)
        grand_total = subtotal + total_gst
        total_items = sum(i["qty"] for i in self.cart)

        self.subtotal_lbl.setText(f"₹{subtotal:.2f}")
        self.gst_lbl.setText(f"₹{total_gst:.2f}")
        self.grand_total_lbl.setText(f"₹{grand_total:.2f}")
        self.item_count_lbl.setText(f"{total_items} वस्तू जोडल्या आहेत / {total_items} item(s)")

    def _remove_selected(self):
        selected = self.cart_table.currentRow()
        if selected >= 0 and selected < len(self.cart):
            self.cart.pop(selected)
            self._refresh_table()
            self._update_totals()

    def _clear_cart(self):
        if not self.cart:
            return
        reply = QMessageBox.question(
            self, "कार्ट साफ करा / Clear Cart",
            "तुम्हाला सर्व वस्तू कार्टमधून काढायच्या आहेत का?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.cart.clear()
            self._refresh_table()
            self._update_totals()

    def _open_search(self):
        from ui.dialogs import SearchProductDialog
        dlg = SearchProductDialog(self)
        if dlg.exec_():
            product = dlg.get_selected_product()
            if product:
                self._add_to_cart(product)

    def _add_custom_product(self):
        dlg = AddProductDialog(self)
        if dlg.exec_():
            product = dlg.get_product()
            if product:
                from database.db import save_custom_product
                save_custom_product(
                    product["barcode"],
                    product["name"],
                    product["price"],
                    product.get("gst", 18.0),
                )
                self._add_to_cart(product)

    def _open_camera_scan(self):
        from ui.dialogs import CameraScannerDialog
        dlg = CameraScannerDialog(self)
        if dlg.exec_():
            barcode = dlg.get_barcode()
            if barcode:
                self._lookup_and_add(barcode)

    # ── Payment Logic ─────────────────────────────────────────────────────────

    def _proceed_to_payment(self):
        if not self.cart:
            QMessageBox.information(
                self, "कार्ट रिक्त आहे / Empty Cart",
                "कृपया पेमेंट करण्यापूर्वी कार्टमध्ये वस्तू जोडा."
            )
            return

        subtotal = sum(i["price"] * i["qty"] for i in self.cart)
        total_gst = sum((i["price"] * i["qty"]) * (i["gst"] / 100) for i in self.cart)
        grand_total = round(subtotal + total_gst, 2)

        dlg = PaymentDialog(
            parent       = self,
            cart         = self.cart,
            subtotal     = subtotal,
            total_gst    = total_gst,
            grand_total  = grand_total,
            current_user = self.current_user,
        )
        if dlg.exec_() == QDialog.Accepted:
            self.cart.clear()
            self._refresh_table()
            self._update_totals()

    def _on_fingerprint_pay(self):
        if not self.cart:
            QMessageBox.information(
                self, "कार्ट रिक्त आहे / Empty Cart",
                "कृपया पेमेंट करण्यापूर्वी कार्टमध्ये वस्तू जोडा."
            )
            return

        subtotal    = sum(i["price"] * i["qty"] for i in self.cart)
        total_gst   = sum(i["price"] * i["qty"] * i["gst"] / 100 for i in self.cart)
        grand_total = round(subtotal + total_gst, 2)

        dlg = FingerprintPaymentDialog(
            serial_port  = self._serial,
            api_base_url = API_BASE_URL,
            amount       = grand_total,
            merchant_id  = MERCHANT_ID,
            parent       = self,
        )

        if dlg.exec_() != QDialog.Accepted or not dlg.payment_result:
            return

        invoice_num = result.get("transaction_id", f"INV-{int(time.time())}")
        try:
            from modules.invoice import generate_invoice
            generate_invoice(
                txn_id            = invoice_num,
                items             = self.cart,
                subtotal          = subtotal,
                total_gst         = total_gst,
                grand_total       = grand_total,
                payment_method    = "जनहित बायोमेट्रिक वॉलेट (Fingerprint)",
                cashier           = self.current_user.get("username", "admin"),
                customer_name     = result.get("customer_name", "सभासद"),
                member_id         = result.get("member_id", ""),
                registered_mobile = result.get("customer_mobile", ""),
                registered_email  = result.get("customer_email", ""),
                balance_before    = float(result.get("balance_before", 0)),
                balance_after     = float(result.get("remaining_balance", 0)),
                user_id           = result.get("user_id"),
            )
        except Exception as exc:
            log.warning("Invoice notice: %s", exc)

        self.cart.clear()
        self._refresh_table()
        self._update_totals()

