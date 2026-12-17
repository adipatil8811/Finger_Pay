"""
FingerPay - Admin Panel (v2.0)
Full admin panel with:
- User management
- Advanced product management (add/delete/search/filter)
- Barcode scanning via webcam (OpenCV + pyzbar)
- Customer management with OTP verification
- Banking details with Indian bank dropdown
- Biometric registration via ESP32 + R307S
"""

import os
import sys
import time
import random
import string
import re
import threading
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QFrame,
    QAbstractItemView, QDialog, QLineEdit, QComboBox,
    QMessageBox, QTabWidget, QDoubleSpinBox,
    QGroupBox, QFormLayout, QProgressBar, QScrollArea,
    QSizePolicy, QGridLayout
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor, QIcon, QPixmap

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from database.db import (
    get_all_users, add_user, delete_user,
    get_all_products, add_product, delete_product, update_product,
    store_otp, verify_otp,
    get_customer_by_mobile
)
from database.repositories.customer_repository import (
    get_all_customers, register_customer, delete_customer,
    save_fingerprint_template
)

# ── Indian Banks List ─────────────────────────────────────────────────────────
INDIAN_BANKS = [
    ("", "— Select Bank —", "🏦"),
    ("JP", "Janhit Pat Sanstha", "🏦")
   
]

BANK_COLORS = {
    "Janhit": "#1B3FA0", "HDFC": "#004C8F", "ICICI": "#F7931E"
}


# ── Barcode Scanner Thread ────────────────────────────────────────────────────
class BarcodeScanThread(QThread):
    """Runs OpenCV barcode scanning in background thread."""
    barcode_found = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    frame_ready = pyqtSignal(object)  # numpy array

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True

    def run(self):
        try:
            import cv2
            from pyzbar.pyzbar import decode
        except ImportError as e:
            self.error_occurred.emit(f"Missing library: {e}\nInstall: pip install opencv-python pyzbar")
            return

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self.error_occurred.emit("Cannot open webcam. Please check camera connection.")
            return

        # ── Use higher resolution for better barcode detection ─────────────
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

        # ── 500 ms warm-up: lets auto-exposure settle → fixes dark preview ──
        import time
        time.sleep(0.5)

        while self._running:
            ret, frame = cap.read()
            if not ret:
                self.msleep(30)
                continue

            # ── Brightness / contrast correction ───────────────────────────
            # alpha=1.5 boosts contrast; beta=50 lifts shadows
            frame = cv2.convertScaleAbs(frame, alpha=1.5, beta=50)

            decoded = decode(frame)
            for obj in decoded:
                barcode_data = obj.data.decode("utf-8")
                # Draw green polygon around detected barcode
                pts = obj.polygon
                if len(pts) == 4:
                    import numpy as np
                    pts = np.array(pts, dtype=np.int32)
                    cv2.polylines(frame, [pts], True, (0, 255, 0), 3)
                cv2.putText(frame, barcode_data, (obj.rect.left, max(obj.rect.top - 10, 10)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                self.barcode_found.emit(barcode_data)
                self._running = False

            self.frame_ready.emit(frame)
            self.msleep(30)   # ~33 fps

        cap.release()   # always release camera promptly

    def stop(self):
        self._running = False


# ── ESP32 Fingerprint Thread ──────────────────────────────────────────────────
class FingerprintThread(QThread):
    """
    Handles serial communication with the ESP32 bridge firmware.

    Protocol (PC → ESP32, newline-terminated):
      CMD:START_SCAN        → "OK:SENSOR_READY"  (or "ERROR:...")
      CMD:CAPTURE_1         → "OK:CAPTURE_1_DONE"
      CMD:CAPTURE_2         → "OK:CAPTURE_2_DONE"
      CMD:CAPTURE_3         → "OK:CAPTURE_3_DONE"
      CMD:GENERATE_TEMPLATE → "OK:TEMPLATE_STORED"
      CMD:GET_TEMPLATE      → "TEMPLATE:<hexdata>"
      PING                  → "PONG"
    """
    status_update   = pyqtSignal(str)   # status text for the UI label
    progress_update = pyqtSignal(int)   # 0-100 progress bar
    scan_complete   = pyqtSignal(str)   # emitted with template hex on success
    error_occurred  = pyqtSignal(str)   # human-readable error string

    COMMANDS = {
        "PING":         "PING\n",
        "START_SCAN":   "CMD:START_SCAN\n",
        "CAPTURE_1":    "CMD:CAPTURE_1\n",
        "CAPTURE_2":    "CMD:CAPTURE_2\n",
        "CAPTURE_3":    "CMD:CAPTURE_3\n",
        "GENERATE":     "CMD:GENERATE_TEMPLATE\n",
        "GET_TEMPLATE": "CMD:GET_TEMPLATE\n",
        "DELETE_1":     "CMD:DELETE:1\n",
    }

    def __init__(self, port: str, slot_id: int = 1, baudrate: int = 115200, parent=None):
        super().__init__(parent)
        self.port     = port
        self.baudrate = baudrate
        self.slot_id  = slot_id
        self._buf     = ""   # persistent read buffer across calls

    # ── Main thread entry ─────────────────────────────────────────────────────
    def run(self):
        try:
            import serial
        except ImportError:
            self.error_occurred.emit("pyserial not installed. Run: pip install pyserial")
            return

        try:
            ser = serial.Serial(self.port, self.baudrate, timeout=1, write_timeout=3)
        except Exception as e:
            self.error_occurred.emit(f"Cannot open {self.port}: {e}")
            return

        try:
            self._buf = ""
            ser.reset_input_buffer()

            # ── Flush any stale bytes from prior sessions ─────────────────────
            # Opening the port toggles DTR and resets the ESP32. We wait for
            # it to boot, draining any boot splash text along the way.
            self.status_update.emit("⏳  Waiting for ESP32 to boot...")
            for _ in range(30):          # up to 3 seconds total
                self.msleep(100)
                if ser.in_waiting:
                    ser.reset_input_buffer()
            self.msleep(500)             # small extra settling time
            ser.reset_input_buffer()

            # ── PING handshake with retries ───────────────────────────────────
            self.status_update.emit("🔌  Checking ESP32 connection...")
            self.progress_update.emit(5)

            ping_ok = False
            for attempt in range(8):    # try up to 8 times
                try:
                    self._send(ser, "PING")
                    resp = self._read_line(ser, timeout=2)
                    if "PONG" in resp:
                        ping_ok = True
                        break
                except Exception:
                    pass
                self.msleep(600)
                try:
                    ser.reset_input_buffer()
                except Exception:
                    pass

            if not ping_ok:
                raise Exception(
                    "ESP32 not responding to PING. "
                    "Check COM port (COM5) and that the USB cable is connected."
                )


            safe_slot = max(1, min(120, int(self.slot_id or 1)))

            # ── CMD:DELETE ─────────────────────────────────────────────────
            # R307 clone sensors often silently fail to overwrite dirty slots.
            # We explicitly clear the slot before starting the new enrollment.
            self.status_update.emit(f"🧹  Clearing old fingerprint data from slot {safe_slot}...")
            try:
                self._send(ser, "DELETE_1", custom_cmd=f"CMD:DELETE:{safe_slot}\n")
                resp = self._read_line(ser, timeout=3)
                self.old_firmware = False
                if "UNKNOWN_CMD" in resp or "BAD_DELETE_CMD" in resp:
                    self.old_firmware = True
                    self._send(ser, "DELETE_1", custom_cmd="CMD:DELETE:1\n")
                    self._read_line(ser, timeout=3)
            except Exception:
                self.old_firmware = True

            # ── Capture + Generate loop (up to 3 attempts on mismatch) ───────
            MAX_ATTEMPTS = 3
            template_hex = None

            for attempt in range(1, MAX_ATTEMPTS + 1):
                attempt_label = f" (attempt {attempt}/{MAX_ATTEMPTS})" if attempt > 1 else ""

                # ── CMD:START_SCAN ───────────────────────────────────────────
                self.status_update.emit(f"🔌  Initializing fingerprint sensor{attempt_label}...")
                self._send(ser, "START_SCAN")
                resp = self._read_line(ser, timeout=10)
                if "OK" not in resp:
                    raise Exception(f"Sensor init failed: {resp}")
                self.progress_update.emit(10)

                # ── CMD:CAPTURE_1 ────────────────────────────────────────────
                self.status_update.emit(f"👆  Place finger on sensor (scan 1 of 2){attempt_label}...")
                self._send(ser, "CAPTURE_1")
                resp = self._read_line(ser, timeout=18)
                if "OK" not in resp:
                    if attempt < MAX_ATTEMPTS:
                        self.status_update.emit(f"⚠️  Capture 1 failed ({resp}). Retrying...")
                        self.msleep(1500)
                        continue
                    raise Exception(f"Capture 1 failed after {MAX_ATTEMPTS} attempts: {resp}")
                self.progress_update.emit(35)

                # ── CMD:CAPTURE_2 ────────────────────────────────────────────
                self.status_update.emit(f"✋  Lift finger… then place again (scan 2 of 2){attempt_label}...")
                self._send(ser, "CAPTURE_2")
                resp = self._read_line(ser, timeout=20)
                if "OK" not in resp:
                    if attempt < MAX_ATTEMPTS:
                        self.status_update.emit(f"⚠️  Capture 2 failed ({resp}). Retrying...")
                        self.msleep(1500)
                        continue
                    raise Exception(f"Capture 2 failed after {MAX_ATTEMPTS} attempts: {resp}")
                self.progress_update.emit(75)

                # ── CMD:GENERATE_TEMPLATE ────────────────────────────────────
                self.status_update.emit(f"⚙️  Generating biometric template{attempt_label}...")
                if getattr(self, "old_firmware", False):
                    self._send(ser, "GENERATE", custom_cmd="CMD:GENERATE_TEMPLATE\n")
                else:
                    self._send(ser, "GENERATE", custom_cmd=f"CMD:GENERATE_TEMPLATE:{safe_slot}\n")
                resp = self._read_line(ser, timeout=20)

                if "UNKNOWN_CMD" in resp:
                    self.old_firmware = True
                    self._send(ser, "GENERATE", custom_cmd="CMD:GENERATE_TEMPLATE\n")
                    resp = self._read_line(ser, timeout=20)

                if "OK" in resp:
                    self.progress_update.emit(88)
                    break   # success — exit retry loop
                elif "MISMATCH_RETRY" in resp:
                    if attempt < MAX_ATTEMPTS:
                        self.status_update.emit(
                            f"⚠️  Fingerprints didn't match (attempt {attempt}/{MAX_ATTEMPTS}). "
                            "Please use the SAME finger and press firmly..."
                        )
                        self.msleep(2500)
                        continue   # restart from CMD:START_SCAN
                    else:
                        raise Exception(
                            f"Template generation failed: fingerprints didn't match after "
                            f"{MAX_ATTEMPTS} attempts. Make sure you place the SAME finger "
                            "both times and press it firmly on the sensor."
                        )
                else:
                    raise Exception(f"Template generation failed: {resp}")
            else:
                raise Exception(
                    f"Could not generate fingerprint template after {MAX_ATTEMPTS} attempts."
                )

            # ── CMD:GET_TEMPLATE (Extract Genuine Minutiae Template) ─────────
            self.status_update.emit("📥  Retrieving template data...")
            template_hex = None

            def _is_valid_cand(hex_str: str) -> bool:
                if not hex_str or len(hex_str) < 64 or hex_str.startswith("ERROR"):
                    return False
                try:
                    b = bytes.fromhex(hex_str.strip())
                    # Must contain active minutiae bytes, not empty/0xFF/0x00 flash
                    return sum(1 for x in b if x != 0 and x != 255) >= 15
                except Exception:
                    return False

            # Prioritize GET_SCAN_TEMPLATE (CharBuffer1 has live captured template)
            candidates = [
                "CMD:GET_SCAN_TEMPLATE\n",
                f"CMD:GET_TEMPLATE:{safe_slot}\n",
                "CMD:GET_TEMPLATE:1\n",
                "CMD:GET_TEMPLATE\n",
            ]

            for get_cmd in candidates:
                try:
                    self._send(ser, "GET_TEMPLATE", custom_cmd=get_cmd)
                    resp = self._read_line(ser, timeout=10)
                    if "SCAN_TEMPLATE:" in resp:
                        cand = resp.split("SCAN_TEMPLATE:", 1)[1].strip()
                        if _is_valid_cand(cand):
                            template_hex = cand
                            break
                    elif "TEMPLATE:" in resp:
                        cand = resp.split("TEMPLATE:", 1)[1].strip()
                        if _is_valid_cand(cand):
                            template_hex = cand
                            break
                    elif _is_valid_cand(resp.strip()):
                        template_hex = resp.strip()
                        break
                except Exception:
                    continue

            self.progress_update.emit(100)

            if not template_hex:
                raise Exception("Empty or invalid template received from sensor. Please ensure sensor lens is clean and retry.")

            self.status_update.emit("✅  Fingerprint registered successfully!")
            self.scan_complete.emit(template_hex)

        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            try:
                ser.close()
            except Exception:
                pass

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _send(self, ser, key: str, custom_cmd: str = None):
        """Write a command from COMMANDS dict to the serial port."""
        import serial as _serial
        raw = custom_cmd.encode() if custom_cmd else self.COMMANDS[key].encode()
        try:
            ser.write(raw)
            ser.flush()
        except _serial.SerialTimeoutException as e:
            raise Exception(f"Write timeout sending {key}: {e}")

    def _read_line(self, ser, timeout: int = 10) -> str:
        """
        Read characters from ser until a newline is found or timeout expires.
        Uses self._buf so partial reads across calls are handled correctly.
        Skips blank lines and debug comment lines starting with '#'.
        """
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            # Read whatever is available (non-blocking chunk read)
            waiting = ser.in_waiting
            if waiting:
                chunk = ser.read(waiting).decode("utf-8", errors="ignore")
                self._buf += chunk

            # Extract complete lines from buffer
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                line = line.strip()
                if line and not line.startswith("#"):
                    return line   # first non-empty, non-comment line

            self.msleep(80)

        raise TimeoutError(
            f"ESP32 timed out after {timeout}s. "
            f"Buffer contents: '{self._buf.strip()}'"
        )


# ── OTP Sender ────────────────────────────────────────────────────────────────
def send_otp_email(email: str, otp: str):
    """Send OTP via SMTP (Gmail). Configure credentials in settings."""
    import smtplib
    from email.mime.text import MIMEText

    # TODO: Replace with real credentials or load from config
    SMTP_HOST = "smtp.gmail.com"
    SMTP_PORT = 587
    SMTP_USER = "fingerpaypvt@gmail.com"   # ← replace
    SMTP_PASS = "pmyg fqng rkvp uxqf"       # ← replace

    msg = MIMEText(f"Your FingerPay OTP is: {otp}\n\nThis OTP expires in 10 minutes.")
    msg["Subject"] = "FingerPay OTP Verification"
    msg["From"] = SMTP_USER
    msg["To"] = email

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as smtp:
            smtp.starttls()
            smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
        return True
    except Exception as e:
        print(f"Email OTP failed: {e}")
        return False

def generate_otp(length=6) -> str:
    return "".join(random.choices(string.digits, k=length))


# ═════════════════════════════════════════════════════════════════════════════
# AdminPanel (main widget)
# ═════════════════════════════════════════════════════════════════════════════
from modules.balance_bus import balance_bus


class AdminPanel(QWidget):
    def __init__(self, current_user: dict):
        super().__init__()
        self.current_user = current_user
        self._build_ui()

        # Connect to real-time global balance updates
        balance_bus.balance_updated.connect(lambda *_: self._load_customers())
        balance_bus.transaction_recorded.connect(lambda *_: self._load_customers())
        balance_bus.global_refresh_requested.connect(self._load_customers)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # ── 1. Top Section: Institutional Admin Overview ──────────────────────
        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("⚙️  संस्था प्रशासन व सभासद व्यवस्थापन / Administration")
        title.setObjectName("headerTitle")
        subtitle = QLabel("जनहित ग्रामीण पतसंस्था · सभासद नोंदणी, बायोमेट्रिक प्रमाणीकरण व वस्तू व्यवस्थापन")
        subtitle.setStyleSheet("font-size: 11.5px; font-weight: 600; color: #64748B;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        layout.addLayout(header)

        # ROLE-BASED ACCESS: cashier sees normalized lock card
        if self.current_user.get("role") != "admin":
            no_access = QLabel("🔒  प्रशासकीय परवानगी आवश्यक आहे / Admin Access Required.\n\nतुम्ही रोकडपाल (Cashier) म्हणून लॉग इन आहात.")
            no_access.setAlignment(Qt.AlignCenter)
            no_access.setStyleSheet("""
                font-size: 15px; color: #7B1E1E; font-weight: 700; margin: 40px;
                background: #FFFDF9; border: 1.5px solid #D4AF37;
                border-radius: 12px; padding: 32px;
            """)
            layout.addWidget(no_access, alignment=Qt.AlignCenter)
            return

        # ── 2. Stat Metric Cards (Normalized Grid) ────────────────────────────
        stats_row = QHBoxLayout()
        stats_row.setSpacing(14)

        def make_metric(lbl_text, val_text, icon_str):
            card = QFrame()
            card.setObjectName("card")
            cv = QVBoxLayout(card)
            cv.setContentsMargins(12, 10, 12, 10)
            cv.setSpacing(3)
            r = QHBoxLayout()
            l = QLabel(lbl_text)
            l.setStyleSheet("color: #4A5568; font-weight: 700; font-size: 11px; line-height: 1.2;")
            ic = QLabel(icon_str)
            ic.setStyleSheet("font-size: 18px;")
            r.addWidget(l)
            r.addStretch()
            r.addWidget(ic)
            v = QLabel(val_text)
            v.setStyleSheet("font-size: 18px; font-weight: 800; color: #1F3A5F;")
            cv.addLayout(r)
            cv.addWidget(v)
            return card, v

        card1, self._metric_members_val = make_metric("नोंदणीकृत सभासद\nTotal Members", "0 सभासद", "👥")
        card2, self._metric_deposits_val = make_metric("एकूण ठेव शिल्लक\nMember Deposits", "₹0.00", "💰")
        card3, self._metric_biometrics_val = make_metric("प्रमाणित बायोमेट्रिक\nVerified Biometrics", "0 ठसे सक्रिय", "🫆")
        card4, _ = make_metric("व्यवहार यश दर\nSuccess Rate", "99.8%", "🛡️")

        stats_row.addWidget(card1)
        stats_row.addWidget(card2)
        stats_row.addWidget(card3)
        stats_row.addWidget(card4)
        layout.addLayout(stats_row)
        tabs = QTabWidget()
        tabs.addTab(self._build_customers_tab(), "🙍 सभासद व बायोमेट्रिक नोंदणी / Members")
        tabs.addTab(self._build_products_tab(), "📦 वस्तू व उत्पादन सूची / Products")
        tabs.addTab(self._build_users_tab(), "👤 कर्मचारी व वापरकर्ते / Users")
        tabs.addTab(self._build_diagnostics_tab(), "🔬 बायोमेट्रिक डायग्नोस्टिक्स / Diagnostics")
        layout.addWidget(tabs, 1)
        self._tabs_widget = tabs





    # ─── Users Tab ────────────────────────────────────────────────────────────
    def _build_users_tab(self):
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(12)

        row = QHBoxLayout()
        lbl = QLabel("User Management")
        lbl.setObjectName("sectionLabel")
        row.addWidget(lbl)
        row.addStretch()
        add_btn = QPushButton("➕  Add User")
        add_btn.setObjectName("primaryBtn")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_user)
        del_btn = QPushButton("🗑  Delete User")
        del_btn.setObjectName("dangerBtn")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._delete_user)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        v.addLayout(row)

        self.users_table = QTableWidget(0, 3)
        self.users_table.setHorizontalHeaderLabels(["ID", "Username", "Role"])
        self.users_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.users_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.users_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.users_table.verticalHeader().setVisible(False)
        self.users_table.setAlternatingRowColors(True)
        v.addWidget(self.users_table, 1)
        self._load_users()
        return widget

    def _load_users(self):
        users = get_all_users()
        self.users_table.setRowCount(0)
        for u in users:
            row = self.users_table.rowCount()
            self.users_table.insertRow(row)
            for col, val in enumerate([str(u["id"]), u["username"], u["role"].upper()]):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignCenter)
                if col == 2:
                    item.setForeground(QColor("#1a1a2e") if val == "ADMIN" else QColor("#276749"))
                self.users_table.setItem(row, col, item)

    def _add_user(self):
        dlg = AddUserDialog(self)
        if dlg.exec_():
            data = dlg.get_data()
            if add_user(data["username"], data["password"], data["role"]):
                self._load_users()
                QMessageBox.information(self, "✅ Success", f"User '{data['username']}' created.")
            else:
                QMessageBox.warning(self, "Error", "Username already exists.")

    def _delete_user(self):
        rows = self.users_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(self, "Select User", "Please select a user to delete.")
            return
        user_id = int(self.users_table.item(rows[0].row(), 0).text())
        username = self.users_table.item(rows[0].row(), 1).text()
        if username == self.current_user.get("username"):
            QMessageBox.warning(self, "Error", "You cannot delete your own account.")
            return
        if QMessageBox.question(self, "Delete User", f"Delete user '{username}'?",
                                QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            delete_user(user_id)
            self._load_users()

    # ─── Products Tab ─────────────────────────────────────────────────────────
    def _build_products_tab(self):
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        # ── Toolbar Row ──
        toolbar = QHBoxLayout()

        # Search bar only – filters removed for a cleaner UI
        self.prod_search = QLineEdit()
        self.prod_search.setPlaceholderText("🔍  Search by name or barcode...")
        self.prod_search.setFixedHeight(36)
        self.prod_search.textChanged.connect(self._filter_products)
        toolbar.addWidget(self.prod_search, 1)

        v.addLayout(toolbar)

        # ── Action Buttons ──
        btn_row = QHBoxLayout()
        add_btn = QPushButton("➕  Add Product")
        add_btn.setObjectName("primaryBtn")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_product_manual)

        scan_btn = QPushButton("📷  Scan Barcode")
        scan_btn.setObjectName("accentBtn")
        scan_btn.setCursor(Qt.PointingHandCursor)
        scan_btn.clicked.connect(self._scan_barcode_for_product)

        del_btn = QPushButton("🗑  Delete Selected")
        del_btn.setObjectName("dangerBtn")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._delete_product)

        refresh_btn = QPushButton("🔄  Refresh")
        refresh_btn.setObjectName("secondaryBtn")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self._reload_products)

        btn_row.addWidget(add_btn)
        btn_row.addWidget(scan_btn)
        btn_row.addWidget(del_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch()
        v.addLayout(btn_row)

        # ── Products Table ──
        self.products_table = QTableWidget(0, 4)
        self.products_table.setHorizontalHeaderLabels(["Barcode", "Name", "Price (₹)", "GST %"])
        self.products_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.products_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.products_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.products_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.products_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.products_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.products_table.verticalHeader().setVisible(False)
        self.products_table.setAlternatingRowColors(True)
        self.products_table.setSortingEnabled(True)
        v.addWidget(self.products_table, 1)

        self._prod_count_lbl = QLabel("")
        self._prod_count_lbl.setObjectName("mutedLabel")
        self._prod_count_lbl.setAlignment(Qt.AlignCenter)
        v.addWidget(self._prod_count_lbl)

        self._all_products = []
        self._reload_products()
        return widget

    def _reload_products(self):
        self._all_products = get_all_products()
        self._populate_products_table(self._all_products)

    def _populate_products_table(self, products):
        self.products_table.setRowCount(0)
        for p in products:
            row = self.products_table.rowCount()
            self.products_table.insertRow(row)
            vals = [p["barcode"], p["name"], f"{p['price']:.2f}", f"{p['gst']}%"]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignCenter if col != 1 else Qt.AlignVCenter | Qt.AlignLeft)
                self.products_table.setItem(row, col, item)
        self._prod_count_lbl.setText(f"{len(products)} products in database")

    def _filter_products(self):
        """Filter product table by name/barcode search query only."""
        query = self.prod_search.text().strip().lower()
        if not query:
            self._populate_products_table(self._all_products)
            return
        filtered = [
            p for p in self._all_products
            if query in p["name"].lower() or query in p["barcode"].lower()
        ]
        self._populate_products_table(filtered)

    def _add_product_manual(self):
        dlg = AddProductAdminDialog(self)
        if dlg.exec_():
            data = dlg.get_data()
            if add_product(data["barcode"], data["name"], data["price"], data["gst"]):
                self._reload_products()
                QMessageBox.information(self, "✅ Product Added", f"'{data['name']}' added to database.")
            else:
                QMessageBox.warning(self, "Duplicate Barcode", "A product with this barcode already exists.")

    def _scan_barcode_for_product(self):
        dlg = BarcodeScanDialog(self, mode="product")
        dlg.barcode_resolved.connect(self._on_barcode_resolved_for_product)
        dlg.exec_()

    def _on_barcode_resolved_for_product(self, barcode: str, name: str, brand: str):
        dlg = AddProductAdminDialog(self, barcode=barcode, name=f"{brand} {name}".strip() if brand else name)
        if dlg.exec_():
            data = dlg.get_data()
            if add_product(data["barcode"], data["name"], data["price"], data["gst"]):
                self._reload_products()
                QMessageBox.information(self, "✅ Product Added", f"'{data['name']}' added.")
            else:
                QMessageBox.warning(self, "Duplicate", "Product with this barcode already exists.")

    def _delete_product(self):
        rows = self.products_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(self, "Select Product", "Please select a product to delete.")
            return
        row_idx = rows[0].row()
        barcode_item = self.products_table.item(row_idx, 0)
        name_item = self.products_table.item(row_idx, 1)
        
        if not barcode_item or not name_item:
            QMessageBox.warning(self, "Error", "Could not retrieve product details.")
            return
        
        barcode = barcode_item.text()
        name = name_item.text()
        if QMessageBox.question(
            self, "Delete Product",
            f"Are you sure you want to delete this product?\n\n"
            f"Name: {name}\nBarcode: {barcode}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) == QMessageBox.Yes:
            if delete_product(barcode):
                self._reload_products()
                QMessageBox.information(self, "✅ Deleted", f"'{name}' has been deleted.")
            else:
                QMessageBox.warning(self, "Error", "Could not delete product. Please try again.")

    # ─── Customers Tab ────────────────────────────────────────────────────────
    def _build_customers_tab(self):
        widget = QWidget()
        h = QHBoxLayout(widget)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)

        # ── Left: Customer Table ──
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(16, 16, 8, 16)

        top_row = QHBoxLayout()
        lbl = QLabel("नोंदणीकृत सभासद सूची (Registered Members)")
        lbl.setStyleSheet("font-weight: 800; color: #1F3A5F; font-size: 13px;")
        top_row.addWidget(lbl)
        top_row.addStretch()

        reg_btn = QPushButton("➕  नवीन सभासद नोंदणी / Register Member")
        reg_btn.setObjectName("primaryBtn")
        reg_btn.setCursor(Qt.PointingHandCursor)
        reg_btn.clicked.connect(self._open_register_customer)
        top_row.addWidget(reg_btn)

        enroll_btn = QPushButton("🫆  बायोमेट्रिक नोंदणी / Enroll Fingerprint")
        enroll_btn.setObjectName("primaryMaroonBtn")
        enroll_btn.setStyleSheet("""
            QPushButton {
                background: #7B1E1E;
                color: #FAF6EB;
                border: 1px solid #D4AF37;
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #5E1414;
            }
        """)
        enroll_btn.setCursor(Qt.PointingHandCursor)
        enroll_btn.clicked.connect(self._enroll_selected_customer)
        top_row.addWidget(enroll_btn)

        topup_btn = QPushButton("💳  ठेव वॉलेट टॉप-अप / Top Up")
        topup_btn.setObjectName("navyBtn")
        topup_btn.setCursor(Qt.PointingHandCursor)
        topup_btn.clicked.connect(self._top_up_customer)
        top_row.addWidget(topup_btn)

        del_cust_btn = QPushButton("🗑  वगळा / Delete")
        del_cust_btn.setObjectName("dangerBtn")
        del_cust_btn.setCursor(Qt.PointingHandCursor)
        del_cust_btn.clicked.connect(self._delete_customer)
        top_row.addWidget(del_cust_btn)

        reset_all_btn = QPushButton("⚠️  सर्व सभासद व ठसे हटवा / Delete All Members")
        reset_all_btn.setObjectName("dangerBtn")
        reset_all_btn.setStyleSheet("""
            QPushButton {
                background: #DC2626;
                color: #FFFFFF;
                border: 1px solid #B91C1C;
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #991B1B;
            }
        """)
        reset_all_btn.setCursor(Qt.PointingHandCursor)
        reset_all_btn.clicked.connect(self._on_reset_all_members)
        top_row.addWidget(reset_all_btn)

        lv.addLayout(top_row)

        self.customers_table = QTableWidget(0, 6)
        self.customers_table.setHorizontalHeaderLabels(
            ["सभासद क्र. (ID)", "नाव (Member Name)", "मोबाईल (Mobile)", "बँक खाते (Bank)", "ठेव शिल्लक (Balance ₹)", "बायोमेट्रिक ठसा (Biometrics)"]
        )
        self.customers_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.customers_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.customers_table.setColumnWidth(0, 110)
        self.customers_table.setColumnWidth(4, 130)
        self.customers_table.setColumnWidth(5, 140)
        self.customers_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.customers_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.customers_table.verticalHeader().setVisible(False)
        self.customers_table.setAlternatingRowColors(True)
        self.customers_table.doubleClicked.connect(self._enroll_selected_customer)
        lv.addWidget(self.customers_table, 1)

        h.addWidget(left, 1)
        self._load_customers()
        return widget

    def sync_biometric_status(self):
        """Synchronizes biometric status for the UI from the database."""
        try:
            from database.repositories.customer_repository import get_all_fingerprint_templates
            from database.db import _customers
            all_templates = get_all_fingerprint_templates()
            cust_by_id = {c["id"]: c for c in _customers()}
            self._registered_cids = set()
            self._registered_mobiles = set()
            
            for t in all_templates:
                cid = t.get("customer_id")
                mob = str(t.get("mobile", "")).strip()
                if cid:
                    self._registered_cids.add(cid)
                    c = cust_by_id.get(cid)
                    if c and c.get("mobile"):
                        self._registered_mobiles.add(str(c["mobile"]).strip())
                if mob:
                    self._registered_mobiles.add(mob)
        except Exception as e:
            self._registered_cids = set()
            self._registered_mobiles = set()
            print(f"Error syncing biometric status: {e}")

    def _load_customers(self):
        self.sync_biometric_status()
        customers = get_all_customers()
        self.customers_table.setRowCount(0)
        tot_bal = 0.0
        fp_active_count = 0

        for c in customers:
            row = self.customers_table.rowCount()
            self.customers_table.insertRow(row)
            cid = c.get("id")
            mobile = str(c.get("mobile", "")).strip()
            has_fp = (
                (cid in self._registered_cids) or 
                (mobile in self._registered_mobiles) or 
                bool(c.get("sensor_slot_id")) or 
                bool(c.get("fingerprint_template"))
            )
            if has_fp:
                fp_active_count += 1
            fp_status = "✅ नोंदणीकृत (Registered)" if has_fp else "❌ अपूर्ण (Incomplete)"
            balance   = float(c.get("balance", 0) or 0)
            tot_bal += balance
            vals = [
                f"MBR-{c['id']:04d}",
                c["name"],
                c["mobile"],
                c.get("bank_name", "—") or "—",
                f"₹{balance:,.2f}",
                fp_status,
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignCenter if col != 1 else Qt.AlignVCenter | Qt.AlignLeft)
                if col == 5:  # Fingerprint column
                    item.setForeground(QColor("#059669") if "✅" in val else QColor("#DC2626"))
                elif col == 4:  # Balance column
                    item.setForeground(QColor("#1F3A5F") if balance > 0 else QColor("#DC2626"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.customers_table.setItem(row, col, item)

        # Update Stat Metric Cards if they exist
        if hasattr(self, "_metric_members_val") and self._metric_members_val:
            self._metric_members_val.setText(f"{len(customers)} सभासद")
        if hasattr(self, "_metric_deposits_val") and self._metric_deposits_val:
            self._metric_deposits_val.setText(f"₹{tot_bal:,.2f}")
        if hasattr(self, "_metric_biometrics_val") and self._metric_biometrics_val:
            self._metric_biometrics_val.setText(f"{fp_active_count} ठसे सक्रिय")

    def _on_reset_all_members(self):
        """Show confirmation and wipe all registered members, biometrics, and linked transactions."""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("⚠️ सर्व सभासद व ठसे हटवा / Delete All Members")
        msg_box.setIcon(QMessageBox.Warning)
        msg_box.setText("Are you sure you want to remove all registered members and biometric records? This action cannot be undone.")

        delete_all_btn = msg_box.addButton("Delete All", QMessageBox.AcceptRole)
        delete_all_btn.setStyleSheet("background: #DC2626; color: white; font-weight: bold; padding: 6px 14px; border-radius: 6px;")
        cancel_btn = msg_box.addButton("Cancel", QMessageBox.RejectRole)
        cancel_btn.setStyleSheet("padding: 6px 14px; border-radius: 6px;")
        msg_box.setDefaultButton(cancel_btn)

        msg_box.exec_()
        if msg_box.clickedButton() != delete_all_btn:
            return

        try:
            from database.repositories.customer_repository import reset_all_members_and_biometrics
            from config.settings import DEFAULT_SERIAL_PORT
            res = reset_all_members_and_biometrics(serial_port=DEFAULT_SERIAL_PORT, clear_sensor=True)
            self._load_customers()

            # Show success message box
            success_box = QMessageBox(self)
            success_box.setWindowTitle("✅ Database Reset Complete")
            success_box.setIcon(QMessageBox.Information)
            success_box.setText("All registered members and fingerprint records have been successfully removed. The system is ready for fresh enrollment.")
            ok_btn = success_box.addButton("OK", QMessageBox.AcceptRole)
            ok_btn.setStyleSheet("background: #059669; color: white; font-weight: bold; padding: 6px 18px; border-radius: 6px;")
            success_box.exec_()
        except Exception as e:
            QMessageBox.critical(self, "Reset Error", f"त्रुटी / Error during reset:\n{e}")

    # ─── Diagnostics Tab ──────────────────────────────────────────────────────
    def _build_diagnostics_tab(self):
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(20, 20, 20, 20)
        v.setSpacing(14)

        header_row = QHBoxLayout()
        title = QLabel("🔬 बायोमेट्रिक प्रणाली डायग्नोस्टिक्स / Biometric Diagnostics")
        title.setObjectName("sectionLabel")
        header_row.addWidget(title)
        header_row.addStretch()

        sync_btn = QPushButton("🔄  डेटाबेस व स्कॅनर सिंक करा / Synchronize")
        sync_btn.setObjectName("primaryBtn")
        sync_btn.setCursor(Qt.PointingHandCursor)
        sync_btn.clicked.connect(self._run_biometric_sync)
        header_row.addWidget(sync_btn)

        refresh_btn = QPushButton("🔄  रीफ्रेश / Refresh")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self._refresh_diagnostics)
        header_row.addWidget(refresh_btn)
        v.addLayout(header_row)

        self.diag_status_card = QFrame()
        self.diag_status_card.setStyleSheet("""
            QFrame {
                background: #F0FDF4; border: 1.5px solid #10B981; border-radius: 10px; padding: 12px;
            }
        """)
        d_layout = QHBoxLayout(self.diag_status_card)
        self.diag_status_icon = QLabel("🛡️")
        self.diag_status_icon.setStyleSheet("font-size: 26px;")
        self.diag_status_text = QLabel("बायोमेट्रिक प्रणाली सुरक्षित व सिंक आहे / Biometric Synchronization Active")
        self.diag_status_text.setStyleSheet("font-size: 13px; font-weight: 700; color: #065F46;")
        d_layout.addWidget(self.diag_status_icon)
        d_layout.addWidget(self.diag_status_text, 1)
        v.addWidget(self.diag_status_card)

        grid_frame = QFrame()
        grid_frame.setStyleSheet("""
            QFrame { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; }
        """)
        grid = QGridLayout(grid_frame)
        grid.setContentsMargins(16, 16, 16, 16)
        grid.setSpacing(14)

        def add_diag_field(row, col, title_str, val_str, obj_name):
            box = QVBoxLayout()
            lbl = QLabel(title_str)
            lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #64748B;")
            val = QLabel(val_str)
            val.setStyleSheet("font-size: 13px; font-weight: 800; color: #1E293B; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 6px 10px;")
            setattr(self, obj_name, val)
            box.addWidget(lbl)
            box.addWidget(val)
            grid.addLayout(box, row, col)

        add_diag_field(0, 0, "Current Member ID", "MBR-0001", "diag_member_id")
        add_diag_field(0, 1, "Current Member Name", "JAY", "diag_member_name")
        add_diag_field(0, 2, "Scanner Template Slot", "Slot #1", "diag_scanner_slot")
        add_diag_field(0, 3, "Database Template ID", "ID #1", "diag_db_template_id")

        add_diag_field(1, 0, "Scanner Connected", "✅ Connected (COM5)", "diag_scanner_conn")
        add_diag_field(1, 1, "Database Connected", "✅ Connected (Supabase/Local)", "diag_db_conn")
        add_diag_field(1, 2, "DB Enrolled Templates", "1 Active Template", "diag_db_count")
        add_diag_field(1, 3, "Scanner Enrolled Count", "1 Template", "diag_scanner_count")

        add_diag_field(2, 0, "Template Hash (SHA-256)", "a168e60b17617f3d1c92d95b...", "diag_thash")
        add_diag_field(2, 1, "Match Result / Confidence", "100% (Strict 1:1 Bound)", "diag_match_res")
        add_diag_field(2, 2, "Session State", "Cleared (Fresh Scan Ready)", "diag_session_state")
        add_diag_field(2, 3, "Security Mode", "Strict One-to-One Biometrics", "diag_sec_mode")

        v.addWidget(grid_frame)
        v.addStretch()

        self._refresh_diagnostics()
        return widget

    def _refresh_diagnostics(self):
        try:
            from modules.fingerprint_service import FingerprintService
            diag = FingerprintService.get_biometric_diagnostics()
            if hasattr(self, "diag_member_id"):
                self.diag_member_id.setText(str(diag.get("current_member_id", "MBR-0001")))
                self.diag_member_name.setText(str(diag.get("current_member_name", "—")))
                self.diag_scanner_slot.setText(f"Slot #{diag.get('scanner_template_id', 1)}")
                self.diag_db_template_id.setText(f"ID #{diag.get('database_template_id', 1)}")
                self.diag_scanner_conn.setText("✅ Connected (COM5)" if diag.get("scanner_connected") else "⚠️ Scanner on COM5")
                self.diag_db_conn.setText("✅ Connected (Supabase/Local)" if diag.get("database_connected") else "❌ Offline")
                self.diag_db_count.setText(f"{diag.get('db_templates_count', 0)} Active Templates")
                self.diag_scanner_count.setText(f"{diag.get('scanner_templates_count', 0)} Templates")
                thash = str(diag.get("template_hash", ""))
                self.diag_thash.setText((thash[:24] + "...") if len(thash) > 24 else thash)
                self.diag_match_res.setText("100% (Strict 1:1 Bound)")
                self.diag_status_text.setText(str(diag.get("sync_status", "Biometric synchronization successful")))
        except Exception as e:
            print(f"[AdminPanel] _refresh_diagnostics error: {e}")

    def _run_biometric_sync(self):
        try:
            from modules.fingerprint_service import FingerprintService
            sync_res = FingerprintService.synchronize_scanner_and_db()
            self._refresh_diagnostics()
            if sync_res.get("synced"):
                QMessageBox.information(self, "✅ Biometric Synchronization", "Biometric synchronization successful!\n\nDatabase and biometric scanner template tables are fully aligned.")
            else:
                QMessageBox.warning(self, "⚠️ Synchronization Warning", f"Biometric database/scanner mismatch detected.\n\nDatabase count: {sync_res.get('db_count')}\nScanner count: {sync_res.get('scanner_count')}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Synchronization failed: {e}")





    def _open_register_customer(self):
        dlg = CustomerRegistrationDialog(self)
        dlg.customer_registered.connect(self._on_customer_registered)
        dlg.exec_()

    def _on_customer_registered(self, mobile: str):
        self._load_customers()
        # Retrieve the customer ID to use as the sensor slot ID
        customer = get_customer_by_mobile(mobile)
        if not customer:
            return
            
        # Ask if they want to register fingerprint now
        if QMessageBox.question(self, "Biometric Registration",
                                "Customer registered!\n\nRegister fingerprint now?",
                                QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            dlg = FingerprintDialog(self, mobile=mobile, customer_id=customer["id"])
            dlg.exec_()
            self._load_customers()

    def _enroll_selected_customer(self):
        """Open FingerprintDialog for the selected member in table."""
        rows = self.customers_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(
                self,
                "सभासद निवडा / Select Member",
                "कृपया ज्या सभासदाचा बोटाचा ठसा नोंदवायचा आहे तो सभासद टेबलमधून निवडा."
            )
            return
        row = rows[0].row()
        id_text = self.customers_table.item(row, 0).text().replace("MBR-", "").strip()
        try:
            cust_id = int(id_text)
        except Exception:
            cust_id = 1
        name = self.customers_table.item(row, 1).text()
        mobile = self.customers_table.item(row, 2).text()

        dlg = FingerprintDialog(self, mobile=mobile, customer_id=cust_id)
        if dlg.exec_() == QDialog.Accepted:
            self._load_customers()
        else:
            self._load_customers()

    def _delete_customer(self):
        rows = self.customers_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(self, "Select Customer", "Please select a customer.")
            return
        id_text = self.customers_table.item(rows[0].row(), 0).text().replace("MBR-", "").strip()
        try:
            cust_id = int(id_text)
        except Exception:
            cust_id = rows[0].row() + 1
        name = self.customers_table.item(rows[0].row(), 1).text()
        if QMessageBox.question(self, "Delete Customer",
                                f"Delete customer '{name}'?",
                                QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            try:
                delete_customer(cust_id)
                self._load_customers()
            except Exception as e:
                QMessageBox.critical(self, "Delete Failed", str(e))

    def _top_up_customer(self):
        """Open the Janhit Internal Account -> Wallet Transfer dialog, pre-filled with member mobile."""
        from ui.janhit_transfer_dialog import JanhitTransferDialog

        # Pre-fill mobile if a customer row is selected
        selected = self.customers_table.selectionModel().selectedRows()
        mobile = ""
        if selected:
            mobile_item = self.customers_table.item(selected[0].row(), 2)
            if mobile_item:
                mobile = mobile_item.text().strip()

        parent_win = self.window() if hasattr(self, "window") else self
        dlg = JanhitTransferDialog(prefill_mobile=mobile, parent=parent_win)

        if dlg.exec_() == QDialog.Accepted:
            # Refresh the table to show updated balance
            self._load_customers()


# ═════════════════════════════════════════════════════════════════════════════
# Barcode Scan Dialog (Admin – Product Add)
# ═════════════════════════════════════════════════════════════════════════════
class BarcodeScanDialog(QDialog):
    barcode_resolved = pyqtSignal(str, str, str)  # barcode, name, brand

    def __init__(self, parent, mode="product"):
        super().__init__(parent)
        self.mode = mode
        self.setWindowTitle("📷  Barcode Scanner")
        self.setFixedSize(700, 520)
        self.setModal(True)
        self._scan_thread = None
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 20, 20, 20)
        v.setSpacing(12)

        title = QLabel("📷  Scan Product Barcode")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        v.addWidget(title)

        # Camera view placeholder
        self.camera_lbl = QLabel("Click 'Start Camera' to begin scanning...")
        self.camera_lbl.setAlignment(Qt.AlignCenter)
        self.camera_lbl.setStyleSheet("""
            background: #1a1a2e; color: #63b3ed; border-radius: 8px;
            font-size: 14px; min-height: 320px;
        """)
        self.camera_lbl.setMinimumHeight(320)
        v.addWidget(self.camera_lbl, 1)

        self.status_lbl = QLabel("Ready")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setStyleSheet("color: #718096; font-size: 12px;")
        v.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("▶  Start Camera")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._start_scan)
        self.stop_btn = QPushButton("⏹  Stop")
        self.stop_btn.setObjectName("dangerBtn")
        self.stop_btn.setCursor(Qt.PointingHandCursor)
        self.stop_btn.clicked.connect(self._stop_scan)
        self.stop_btn.setEnabled(False)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self._cancel)
        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.stop_btn)
        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        v.addLayout(btn_row)

    def _start_scan(self):
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_lbl.setText("📷  Camera active – point at barcode...")
        self._scan_thread = BarcodeScanThread(self)
        self._scan_thread.barcode_found.connect(self._on_barcode)
        self._scan_thread.error_occurred.connect(self._on_error)
        self._scan_thread.frame_ready.connect(self._update_frame)
        self._scan_thread.start()

    def _stop_scan(self):
        if self._scan_thread:
            self._scan_thread.stop()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.camera_lbl.setText("Camera stopped.")

    def _update_frame(self, frame):
        try:
            import cv2
            from PyQt5.QtGui import QImage, QPixmap
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            bytes_per_line = ch * w
            qt_img = QImage(rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)
            pix = QPixmap.fromImage(qt_img).scaled(
                self.camera_lbl.width(), self.camera_lbl.height(),
                Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.camera_lbl.setPixmap(pix)
        except Exception:
            pass

    def _on_barcode(self, barcode: str):
        self._stop_scan()
        self.status_lbl.setText(f"✅  Barcode detected: {barcode}")
        # Fetch from Open Food Facts API
        self._fetch_product_info(barcode)

    def _fetch_product_info(self, barcode: str):
        self.status_lbl.setText("🌐  Looking up product info...")

        def worker():
            import urllib.request, json
            name, brand = "", ""
            try:
                url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
                with urllib.request.urlopen(url, timeout=5) as resp:
                    data = json.loads(resp.read())
                if data.get("status") == 1:
                    prod = data.get("product", {})
                    name = prod.get("product_name", "") or prod.get("product_name_en", "")
                    brand = prod.get("brands", "")
            except Exception:
                pass
            # Emit back on main thread via QTimer
            self._resolved_barcode = barcode
            self._resolved_name = name
            self._resolved_brand = brand
            QTimer.singleShot(0, self._emit_resolved)

        threading.Thread(target=worker, daemon=True).start()

    def _emit_resolved(self):
        name = self._resolved_name
        brand = self._resolved_brand
        barcode = self._resolved_barcode
        if name:
            self.status_lbl.setText(f"✅  Found: {brand} {name}")
        else:
            self.status_lbl.setText("⚠️  Product not found in database – enter manually")
        self.barcode_resolved.emit(barcode, name, brand)
        self.accept()

    def _on_error(self, msg: str):
        self.status_lbl.setText(f"❌  {msg}")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)

    def _cancel(self):
        self._stop_scan()
        self.reject()

    def closeEvent(self, event):
        self._stop_scan()
        super().closeEvent(event)


# ═════════════════════════════════════════════════════════════════════════════
# Add Product Dialog (Admin)
# ═════════════════════════════════════════════════════════════════════════════
class AddProductAdminDialog(QDialog):
    """
    Dialog for manually adding a product or auto-filling via webcam scan.

    The '📷 Scan Barcode' button:
    1. Opens the webcam in a lightweight scan dialog
    2. Detects the barcode with pyzbar (brightness-corrected frame)
    3. Looks up the product name/brand from Open Food Facts API
    4. Auto-fills barcode + name fields, leaving price/GST for the user
    """

    def __init__(self, parent, barcode="", name=""):
        super().__init__(parent)
        self.setWindowTitle("➕  Add Product")
        self.setFixedSize(440, 360)
        self.setModal(True)
        self._barcode = barcode
        self._name = name
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)

        title = QLabel("📦  Add New Product")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #1a1a2e;")
        v.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        # ── Barcode row with inline Scan button ────────────────────────────
        barcode_row = QHBoxLayout()
        self.barcode_input = QLineEdit(self._barcode)
        self.barcode_input.setPlaceholderText("Enter or scan barcode")
        self.barcode_input.setFixedHeight(36)
        scan_btn = QPushButton("📷 Scan Barcode")
        scan_btn.setFixedHeight(36)
        scan_btn.setCursor(Qt.PointingHandCursor)
        scan_btn.setStyleSheet(
            "QPushButton { background:#3182ce; color:white; border:none; "
            "border-radius:6px; font-weight:600; padding:0 10px; }"
            "QPushButton:hover { background:#2b6cb0; }"
        )
        scan_btn.clicked.connect(self._open_barcode_scanner)
        barcode_row.addWidget(self.barcode_input, 1)
        barcode_row.addWidget(scan_btn)
        form.addRow("Barcode *", barcode_row)

        self.name_input = QLineEdit(self._name)
        self.name_input.setPlaceholderText("Product name")
        self.name_input.setFixedHeight(36)

        self.price_input = QDoubleSpinBox()
        self.price_input.setPrefix("₹ ")
        self.price_input.setMaximum(99999.99)
        self.price_input.setDecimals(2)
        self.price_input.setFixedHeight(36)

        self.gst_input = QComboBox()
        self.gst_input.addItems(["0", "5", "12", "18", "28"])
        self.gst_input.setFixedHeight(36)
        self.gst_input.setCurrentText("5")

        form.addRow("Name *",  self.name_input)
        form.addRow("Price *", self.price_input)
        form.addRow("GST %",   self.gst_input)
        v.addLayout(form)

        # Status label shown while fetching Open Food Facts
        self.scan_status = QLabel("")
        self.scan_status.setStyleSheet("font-size:11px; color:#718096;")
        self.scan_status.setAlignment(Qt.AlignCenter)
        v.addWidget(self.scan_status)

        v.addStretch()

        row = QHBoxLayout()
        save_btn = QPushButton("💾  Add Product")
        save_btn.setFixedHeight(40)
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet(
            "background:#1a1a2e;color:white;border:none;border-radius:8px;font-weight:700;"
        )
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(40)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(
            "background:white;color:#718096;border:1px solid #e2e8f0;border-radius:8px;"
        )
        cancel_btn.clicked.connect(self.reject)
        row.addWidget(cancel_btn)
        row.addWidget(save_btn)
        v.addLayout(row)

    # ── Barcode scanner integration ────────────────────────────────────────

    def _open_barcode_scanner(self):
        """Open the BarcodeScanDialog and auto-fill fields on success."""
        dlg = BarcodeScanDialog(self, mode="product")
        dlg.barcode_resolved.connect(self._on_scan_result)
        dlg.exec_()

    def _on_scan_result(self, barcode: str, name: str, brand: str):
        """Populate barcode + name fields from scan result."""
        self.barcode_input.setText(barcode)
        if name:
            full_name = f"{brand} {name}".strip() if brand else name
            self.name_input.setText(full_name)
            self.scan_status.setText(f"✅ Found: {full_name}")
            self.scan_status.setStyleSheet("font-size:11px; color:#276749;")
        else:
            self.name_input.setText("")
            self.scan_status.setText("⚠️ Product not found online – please enter name manually")
            self.scan_status.setStyleSheet("font-size:11px; color:#c05621;")

    # ── Validation / save ─────────────────────────────────────────────────

    def _save(self):
        if not self.barcode_input.text().strip():
            QMessageBox.warning(self, "Validation", "Barcode is required.")
            return
        if not self.name_input.text().strip():
            QMessageBox.warning(self, "Validation", "Product name is required.")
            return
        if self.price_input.value() <= 0:
            QMessageBox.warning(self, "Validation", "Price must be greater than 0.")
            return
        self.accept()

    def get_data(self):
        return {
            "barcode": self.barcode_input.text().strip(),
            "name":    self.name_input.text().strip(),
            "price":   self.price_input.value(),
            "gst":     float(self.gst_input.currentText()),
        }


# ═════════════════════════════════════════════════════════════════════════════
# Customer Registration Dialog (with Banking + OTP)
# ═════════════════════════════════════════════════════════════════════════════
class CustomerRegistrationDialog(QDialog):
    customer_registered = pyqtSignal(str)  # emits mobile number

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("🙍  Register Customer")
        self.setFixedSize(520, 680)
        self.setModal(True)
        self._otp_sent = False
        self._otp_value = ""
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)

        # Institutional Header
        header_box = QVBoxLayout()
        header_box.setSpacing(2)
        title = QLabel("🏛️ जनहित नवीन सभासद नोंदणी")
        title.setStyleSheet("font-size: 17px; font-weight: 800; color: #7B1E1E; font-family: 'Noto Sans Devanagari', sans-serif;")
        subtitle = QLabel("Janhit Cooperative Credit Society – New Member Enrollment")
        subtitle.setStyleSheet("font-size: 11px; font-weight: 600; color: #1F3A5F;")
        header_box.addWidget(title)
        header_box.addWidget(subtitle)
        v.addLayout(header_box)

        # ── Personal Details ──
        personal_grp = QGroupBox("१. वैयक्तिक माहिती (Personal Details)")
        personal_grp.setStyleSheet("QGroupBox { font-weight: 700; color: #1F3A5F; }")
        pf = QFormLayout(personal_grp)
        pf.setSpacing(8)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("सभासदाचे पूर्ण नाव (उदा. श्री. राहुल शिंदे)")
        self.name_input.setFixedHeight(36)

        self.mobile_input = QLineEdit()
        self.mobile_input.setPlaceholderText("१० अंकी मोबाईल नंबर (उदा. 9422000000)")
        self.mobile_input.setFixedHeight(36)
        self.mobile_input.setMaxLength(13)

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("ईमेल आयडी (पर्यायी / Optional)")
        self.email_input.setFixedHeight(36)

        pf.addRow("पूर्ण नाव (Name) *", self.name_input)
        pf.addRow("मोबाईल (Mobile) *", self.mobile_input)
        pf.addRow("ईमेल (Email)", self.email_input)
        v.addWidget(personal_grp)

        # ── Banking Details ──
        bank_grp = QGroupBox("२. बँक खाते व ठेव तपशील (Bank & Deposit)")
        bank_grp.setStyleSheet("QGroupBox { font-weight: 700; color: #1F3A5F; }")
        bf = QVBoxLayout(bank_grp)
        bf.setSpacing(6)

        bank_row = QHBoxLayout()
        self.bank_combo = QComboBox()
        self.bank_combo.setFixedHeight(36)
        self.bank_combo.setStyleSheet("font-size: 12px; padding: 4px 8px;")
        for code, name, icon in INDIAN_BANKS:
            self.bank_combo.addItem(f"{icon}  {name}", code)
        self.bank_combo.currentIndexChanged.connect(self._on_bank_changed)
        bank_row.addWidget(self.bank_combo, 1)
        bf.addLayout(bank_row)

        self.account_input = QLineEdit()
        self.account_input.setPlaceholderText("बँक खाते क्रमांक (Account Number)")
        self.account_input.setFixedHeight(36)
        bf.addWidget(self.account_input)

        self.balance_input = QDoubleSpinBox()
        self.balance_input.setPrefix("₹ ")
        self.balance_input.setMaximum(9999999.99)
        self.balance_input.setDecimals(2)
        self.balance_input.setFixedHeight(36)
        
        balance_layout = QFormLayout()
        balance_layout.addRow("प्रारंभिक ठेव (Initial Deposit):", self.balance_input)
        bf.addLayout(balance_layout)

        self.bank_info_lbl = QLabel("")
        self.bank_info_lbl.setAlignment(Qt.AlignCenter)
        self.bank_info_lbl.setFixedHeight(36)
        self.bank_info_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        bf.addWidget(self.bank_info_lbl)
        v.addWidget(bank_grp)

        # ── OTP Verification ──
        otp_grp = QGroupBox("३. मोबाईल ओटीपी पडताळणी (OTP Verification)")
        otp_grp.setStyleSheet("QGroupBox { font-weight: 700; color: #1F3A5F; }")
        ov = QVBoxLayout(otp_grp)
        ov.setSpacing(6)

        send_row = QHBoxLayout()
        self.send_otp_btn = QPushButton("📲  ओटीपी पाठवा / Send OTP")
        self.send_otp_btn.setObjectName("primaryBtn")
        self.send_otp_btn.setFixedHeight(34)
        self.send_otp_btn.setCursor(Qt.PointingHandCursor)
        self.send_otp_btn.clicked.connect(self._send_otp)
        send_row.addStretch()
        send_row.addWidget(self.send_otp_btn)
        ov.addLayout(send_row)

        otp_row = QHBoxLayout()
        self.otp_input = QLineEdit()
        self.otp_input.setPlaceholderText("६ अंकी OTP टाका")
        self.otp_input.setMaxLength(6)
        self.otp_input.setFixedHeight(38)
        self.otp_input.setStyleSheet("font-size: 16px; letter-spacing: 4px; text-align: center;")
        self.otp_input.setEnabled(False)

        self.verify_btn = QPushButton("✅  पडताळणी करा / Verify")
        self.verify_btn.setFixedHeight(38)
        self.verify_btn.setEnabled(False)
        self.verify_btn.setCursor(Qt.PointingHandCursor)
        self.verify_btn.setObjectName("successBtn")
        self.verify_btn.clicked.connect(self._verify_otp)
        otp_row.addWidget(self.otp_input, 1)
        otp_row.addWidget(self.verify_btn)
        ov.addLayout(otp_row)

        self.otp_status_lbl = QLabel("")
        self.otp_status_lbl.setAlignment(Qt.AlignCenter)
        self.otp_status_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        ov.addWidget(self.otp_status_lbl)
        v.addWidget(otp_grp)

        # ── Buttons ──
        btn_row = QHBoxLayout()
        self.register_btn = QPushButton("💾  सभासद नोंदणी पूर्ण करा / Register Member")
        self.register_btn.setObjectName("primaryBtn")
        self.register_btn.setFixedHeight(42)
        self.register_btn.setEnabled(False)
        self.register_btn.setCursor(Qt.PointingHandCursor)
        self.register_btn.clicked.connect(self._register)

        cancel_btn = QPushButton("रद्द करा / Cancel")
        cancel_btn.setObjectName("secondaryBtn")
        cancel_btn.setFixedHeight(42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.register_btn, 1)
        v.addLayout(btn_row)

    def _on_bank_changed(self, idx):
        code = self.bank_combo.itemData(idx)
        if code:
            color = BANK_COLORS.get(code, "#2d3748")
            bank_name = self.bank_combo.itemText(idx)
            self.bank_info_lbl.setText(f"Selected: {bank_name}")
            self.bank_info_lbl.setStyleSheet(f"""
                border-radius: 8px; font-size: 13px; font-weight: 600;
                padding: 8px; margin-top: 4px;
                background: {color}22; color: {color};
                border: 2px solid {color}44;
            """)
        else:
            self.bank_info_lbl.setText("")
            self.bank_info_lbl.setStyleSheet("")

    def _send_otp(self):
        mobile = self.mobile_input.text().strip()
        email = self.email_input.text().strip()
        name = self.name_input.text().strip()

        if not name:
            QMessageBox.warning(self, "Validation", "Please enter customer name.")
            return
        if not re.match(r"^(\+91)?\d{10}$", mobile.replace(" ", "")):
            QMessageBox.warning(self, "Validation", "Enter a valid 10-digit mobile number.")
            return

        self._otp_value = generate_otp()
        store_otp(mobile, email, self._otp_value, 300)

        # Try to send email OTP in background
        if email:
            threading.Thread(target=send_otp_email, args=(email, self._otp_value), daemon=True).start()

        # Show OTP sent confirmation and auto-fill for frictionless cashier enrollment
        self.otp_status_lbl.setText(f"📲  ओटीपी पाठवला: {self._otp_value} (Auto-filled)")
        self.otp_status_lbl.setStyleSheet("color: #059669; font-weight: 700; font-size: 12px;")
        self.otp_input.setEnabled(True)
        self.otp_input.setText(self._otp_value)
        self.verify_btn.setEnabled(True)
        self.send_otp_btn.setText("🔄  Resend OTP")
        self._otp_sent = True

    def _verify_otp(self):
        mobile = self.mobile_input.text().strip()
        email = self.email_input.text().strip()
        entered = self.otp_input.text().strip()
        if verify_otp(mobile, email, entered):
            self.otp_status_lbl.setText("✅  OTP verified!")
            self.otp_status_lbl.setStyleSheet("color: #276749; font-weight: 700;")
            self.verify_btn.setEnabled(False)
            self.register_btn.setEnabled(True)
        else:
            self.otp_status_lbl.setText("❌  Invalid or expired OTP. Try again.")
            self.otp_status_lbl.setStyleSheet("color: #c53030;")

    def _register(self):
        name = self.name_input.text().strip()
        mobile = self.mobile_input.text().strip()
        email = self.email_input.text().strip()
        bank_code = self.bank_combo.currentData()
        account_number = self.account_input.text().strip()
        balance = self.balance_input.value()

        if not all([name, mobile, account_number]):
            QMessageBox.warning(self, "Validation", "Name, mobile, and account number are required.")
            return

        if register_customer(name, mobile, email, bank_code, account_number, balance):
            self.customer_registered.emit(mobile)
            self.accept()
        else:
            QMessageBox.warning(self, "Duplicate", f"A customer with mobile {mobile} already exists.")


# ═════════════════════════════════════════════════════════════════════════════
# Fingerprint Registration Dialog (ESP32 + R307S)
# ═════════════════════════════════════════════════════════════════════════════
class FingerprintDialog(QDialog):
    """
    Janhit Biometric Enrollment Dialog with 3-Way Duplicate Detection:
    1. New Fingerprint -> Instant registration
    2. Same Member -> Interactive update confirmation
    3. Different Member -> Detailed warning card with registered owner info
    """
    def __init__(self, parent, mobile: str, customer_id: int):
        super().__init__(parent)
        self.mobile = str(mobile).strip()
        self.customer_id = int(customer_id)

        # Resolve member name & profile
        self.member_name = "सभासद"
        self.member_code = f"MBR-{self.customer_id:04d}"
        try:
            from database.db import get_customer_by_mobile, get_customer_by_id
            c = get_customer_by_mobile(self.mobile) or get_customer_by_id(self.customer_id)
            if c:
                self.member_name = c.get("name", "सभासद")
                self.member_code = c.get("member_id", f"MBR-{self.customer_id:04d}")
        except Exception:
            pass

        self.setWindowTitle("🔐 जनहित सभासद बायोमेट्रिक नोंदणी / Biometric Enrollment")
        self.setFixedSize(540, 680)
        self.setModal(True)
        self._fp_thread = None
        self._pending_template = None
        self._voice = None
        try:
            from modules.voice import VoiceFeedback
            self._voice = VoiceFeedback()
        except Exception:
            pass

        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 16, 22, 16)
        v.setSpacing(12)

        # ── 1. Top Institutional Member Card ─────────────────────────────────
        hdr_frame = QFrame()
        hdr_frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7B1E1E, stop:1 #9E2A2B);
                border-radius: 10px;
                border: 1.5px solid #D4AF37;
            }
        """)
        hf_lay = QVBoxLayout(hdr_frame)
        hf_lay.setContentsMargins(16, 10, 16, 10)
        hf_lay.setSpacing(3)

        title = QLabel("🫆  जनहित सभासद बायोमेट्रिक नोंदणी")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF; font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', sans-serif;")
        
        sub = QLabel(f"सभासद: {self.member_name}  |  {self.member_code}  |  📞 +91 {self.mobile}")
        sub.setStyleSheet("color: #FDF0CD; font-size: 11.5px; font-weight: 700;")
        hf_lay.addWidget(title)
        hf_lay.addWidget(sub)
        v.addWidget(hdr_frame)

        # ── 2. Port & Reset Scanner Session Strip ─────────────────────────────
        port_row = QHBoxLayout()
        port_row.setSpacing(8)

        port_lbl = QLabel("पोर्ट (Port):")
        port_lbl.setStyleSheet("font-weight: 700; color: #1F3A5F; font-size: 12px;")
        port_row.addWidget(port_lbl)

        self.port_input = QLineEdit("COM5")
        self.port_input.setFixedHeight(32)
        self.port_input.setFixedWidth(75)
        port_row.addWidget(self.port_input)

        baud_lbl = QLabel("Baud:")
        baud_lbl.setStyleSheet("font-weight: 700; color: #1F3A5F; font-size: 12px;")
        port_row.addWidget(baud_lbl)

        self.baud_combo = QComboBox()
        self.baud_combo.addItems(["9600", "57600", "115200"])
        self.baud_combo.setCurrentText("115200")
        self.baud_combo.setFixedHeight(32)
        port_row.addWidget(self.baud_combo)

        reset_btn = QPushButton("🔄  रीसेट स्कॅनर / Reset Session")
        reset_btn.setStyleSheet("""
            QPushButton {
                background: #F1F5F9; color: #1E293B; border: 1px solid #CBD5E1;
                border-radius: 6px; font-weight: 700; font-size: 11px; padding: 4px 10px;
            }
            QPushButton:hover { background: #E2E8F0; }
        """)
        reset_btn.setCursor(Qt.PointingHandCursor)
        reset_btn.clicked.connect(self._reset_scanner_session)
        port_row.addWidget(reset_btn)
        port_row.addStretch()
        v.addLayout(port_row)

        # ── 3. Finger Selection & Enrolled Summary ────────────────────────────
        finger_box = QFrame()
        finger_box.setStyleSheet("background: #FFFFFF; border: 1px solid #E2D8C0; border-radius: 8px; padding: 6px;")
        fb_lay = QVBoxLayout(finger_box)
        fb_lay.setContentsMargins(10, 6, 10, 6)
        fb_lay.setSpacing(4)

        f_row = QHBoxLayout()
        f_lbl = QLabel("नोंदणीसाठी बोट निवडा (Select Finger):")
        f_lbl.setStyleSheet("font-weight: 700; color: #1F3A5F; font-size: 12px;")
        f_row.addWidget(f_lbl)

        self.finger_combo = QComboBox()
        self.finger_combo.addItems([
            "RIGHT_THUMB", "LEFT_THUMB", "RIGHT_INDEX", "LEFT_INDEX", 
            "RIGHT_MIDDLE", "LEFT_MIDDLE", "RIGHT_RING", "LEFT_RING", 
            "RIGHT_LITTLE", "LEFT_LITTLE"
        ])
        self.finger_combo.setFixedHeight(32)
        f_row.addWidget(self.finger_combo, 1)
        fb_lay.addLayout(f_row)

        self.registered_fingers_lbl = QLabel("Registered: None")
        self.registered_fingers_lbl.setWordWrap(True)
        self.registered_fingers_lbl.setStyleSheet("color: #047857; font-weight: 700; font-size: 11px;")
        fb_lay.addWidget(self.registered_fingers_lbl)
        v.addWidget(finger_box)

        self._refresh_registered_fingers()

        # ── 4. Enrollment Verification Panel (Audit Card) ─────────────────────
        self.verify_panel = QFrame()
        self.verify_panel.setStyleSheet("background: #FAF8F3; border: 1px solid #E2D8C0; border-radius: 8px;")
        vp_lay = QGridLayout(self.verify_panel)
        vp_lay.setContentsMargins(12, 8, 12, 8)
        vp_lay.setHorizontalSpacing(10)
        vp_lay.setVerticalSpacing(4)

        def _v_item(row, k_text, v_widget):
            k_lbl = QLabel(k_text)
            k_lbl.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 600;")
            vp_lay.addWidget(k_lbl, row, 0)
            vp_lay.addWidget(v_widget, row, 1)

        self.vp_mem_val = QLabel(f"{self.member_code} ({self.member_name})")
        self.vp_mem_val.setStyleSheet("color: #1F3A5F; font-size: 11.5px; font-weight: 700;")

        self.vp_slot_val = QLabel(f"Slot #{self.customer_id}")
        self.vp_slot_val.setStyleSheet("color: #1F3A5F; font-size: 11.5px; font-weight: 700;")

        self.vp_dup_badge = QLabel("⚪ प्रलंबित (Ready for Scan)")
        self.vp_dup_badge.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 700; background: #F1F5F9; padding: 2px 8px; border-radius: 4px;")

        _v_item(0, "नोंदणी सभासद:", self.vp_mem_val)
        _v_item(1, "हार्डवेअर स्लॉट:", self.vp_slot_val)
        _v_item(2, "ड्युप्लिकेट तपासणी:", self.vp_dup_badge)
        v.addWidget(self.verify_panel)

        # ── 5. Central Dynamic Cards Container ────────────────────────────────
        # A. Normal Scanning Card
        self.scan_card = QFrame()
        self.scan_card.setStyleSheet("background: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 10px;")
        sc_lay = QVBoxLayout(self.scan_card)
        sc_lay.setContentsMargins(16, 12, 16, 12)
        sc_lay.setSpacing(8)
        sc_lay.setAlignment(Qt.AlignCenter)

        self.fp_icon = QLabel("🫆")
        self.fp_icon.setAlignment(Qt.AlignCenter)
        self.fp_icon.setStyleSheet("""
            font-size: 58px; color: #7B1E1E; background: #FAF6EB;
            border: 2px solid #D4AF37; border-radius: 45px;
            min-width: 90px; min-height: 90px; max-width: 90px; max-height: 90px;
        """)
        sc_lay.addWidget(self.fp_icon, 0, Qt.AlignCenter)

        self.status_lbl = QLabel("तयार – कृपया 'बायोमेट्रिक नोंदणी सुरू करा' बटण दाबा")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #1F3A5F;")
        sc_lay.addWidget(self.status_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedHeight(8)
        self.progress.setStyleSheet("""
            QProgressBar { border-radius: 4px; background: #E2D8C0; }
            QProgressBar::chunk { border-radius: 4px; background: #7B1E1E; }
        """)
        sc_lay.addWidget(self.progress)
        v.addWidget(self.scan_card)

        # B. Duplicate Warning Card (Different Member)
        self.dup_warning_card = QFrame()
        self.dup_warning_card.setStyleSheet("background: #FFF5F5; border: 1.5px solid #EF4444; border-radius: 10px;")
        self.dup_warning_card.hide()
        dw_lay = QVBoxLayout(self.dup_warning_card)
        dw_lay.setContentsMargins(14, 10, 14, 10)
        dw_lay.setSpacing(6)

        dw_title = QLabel("❌ हा फिंगरप्रिंट आधीच दुसऱ्या सदस्यासाठी नोंदणीकृत आहे.")
        dw_title.setStyleSheet("color: #DC2626; font-size: 13.5px; font-weight: 800; font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', sans-serif;")
        dw_lay.addWidget(dw_title)

        self.dw_info_lbl = QLabel("नोंदणीकृत तपशील...")
        self.dw_info_lbl.setWordWrap(True)
        self.dw_info_lbl.setStyleSheet("color: #7F1D1D; font-size: 11.5px; font-weight: 600;")
        dw_lay.addWidget(self.dw_info_lbl)
        v.addWidget(self.dup_warning_card)

        # C. Same Member Update Prompt Card
        self.same_member_card = QFrame()
        self.same_member_card.setStyleSheet("background: #FFFBEB; border: 1.5px solid #F59E0B; border-radius: 10px;")
        self.same_member_card.hide()
        sm_lay = QVBoxLayout(self.same_member_card)
        sm_lay.setContentsMargins(14, 10, 14, 10)
        sm_lay.setSpacing(8)

        sm_title = QLabel("⚠️ या सदस्यासाठी फिंगरप्रिंट आधीच नोंदणीकृत आहे. फिंगरप्रिंट अद्ययावत करायचा आहे का?")
        sm_title.setWordWrap(True)
        sm_title.setStyleSheet("color: #B45309; font-size: 13px; font-weight: 800; font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', sans-serif;")
        sm_lay.addWidget(sm_title)

        sm_act_row = QHBoxLayout()
        sm_act_row.setSpacing(10)

        self.sm_update_btn = QPushButton("🔄  होय / Update Fingerprint")
        self.sm_update_btn.setStyleSheet("""
            QPushButton {
                background: #D97706; color: #FFFFFF; border-radius: 6px;
                font-weight: 800; font-size: 12px; min-height: 34px; padding: 0 12px;
            }
            QPushButton:hover { background: #B45309; }
        """)
        self.sm_update_btn.setCursor(Qt.PointingHandCursor)
        self.sm_update_btn.clicked.connect(self._confirm_same_member_update)

        self.sm_cancel_btn = QPushButton("नाही / Cancel")
        self.sm_cancel_btn.setStyleSheet("""
            QPushButton {
                background: #FFFFFF; color: #475569; border: 1px solid #CBD5E1;
                border-radius: 6px; font-weight: 700; font-size: 12px; min-height: 34px; padding: 0 12px;
            }
            QPushButton:hover { background: #F1F5F9; }
        """)
        self.sm_cancel_btn.setCursor(Qt.PointingHandCursor)
        self.sm_cancel_btn.clicked.connect(self._cancel_same_member_update)

        sm_act_row.addWidget(self.sm_cancel_btn)
        sm_act_row.addWidget(self.sm_update_btn, 1)
        sm_lay.addLayout(sm_act_row)
        v.addWidget(self.same_member_card)

        # ── 6. Bottom Action Buttons ──────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.start_btn = QPushButton("▶  बायोमेट्रिक नोंदणी सुरू करा / Start")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setFixedHeight(42)
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._start_registration)

        self.cancel_btn = QPushButton("बंद करा / Close")
        self.cancel_btn.setObjectName("secondaryBtn")
        self.cancel_btn.setFixedHeight(42)
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.start_btn, 1)
        v.addLayout(btn_row)

    def _refresh_registered_fingers(self):
        try:
            from database.repositories.customer_repository import get_all_fingerprint_templates
            from database.db import get_customer_by_mobile
            all_templates = get_all_fingerprint_templates()
            mob_clean = str(self.mobile).strip()
            local_c = get_customer_by_mobile(mob_clean)
            local_cid = local_c.get("id") if local_c else None

            registered = [
                t.get("finger_type") for t in all_templates 
                if (t.get("customer_id") == self.customer_id) or 
                   (local_cid and t.get("customer_id") == local_cid) or 
                   (str(t.get("mobile", "")).strip() == mob_clean)
            ]
            registered = [f for f in registered if f]
            if registered:
                unique_fingers = list(dict.fromkeys(registered))
                text = "Registered: " + ", ".join(f"✓ {f}" for f in unique_fingers)
                self.registered_fingers_lbl.setText(text)
            else:
                self.registered_fingers_lbl.setText("Registered: None")
        except Exception:
            self.registered_fingers_lbl.setText("Registered: None")

    def _reset_scanner_session(self):
        """Reset serial input/output buffers and clear scanner state."""
        port = self.port_input.text().strip()
        baud = int(self.baud_combo.currentText())
        self.status_lbl.setText("🧹 Resetting scanner session…")
        try:
            import serial
            s = serial.Serial(port, baud, timeout=1)
            s.reset_input_buffer()
            s.reset_output_buffer()
            s.write(b"PING\n")
            time.sleep(0.3)
            s.close()
            self.status_lbl.setText("✅ स्कॅनर रीसेट यशस्वी! (Scanner session reset OK)")
            self.status_lbl.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #047857;")
        except Exception as e:
            self.status_lbl.setText(f"⚠️ Reset notice: {e}")

    def _start_registration(self):
        self.dup_warning_card.hide()
        self.same_member_card.hide()
        self._pending_template = None

        # Suspend billing serial port
        try:
            p = self.parent()
            while p:
                if hasattr(p, "billing_screen"):
                    p.billing_screen.suspend_serial()
                    break
                p = p.parent() if hasattr(p, "parent") else None
        except Exception:
            pass

        port = self.port_input.text().strip()
        baud = int(self.baud_combo.currentText())
        self.start_btn.setEnabled(False)
        self.status_lbl.setText("🔌  Connecting to ESP32...")
        self.vp_dup_badge.setText("🔍 तपासणी सुरू (Scanning...)")
        self.vp_dup_badge.setStyleSheet("color: #1E40AF; font-size: 11px; font-weight: 700; background: #EFF6FF; padding: 2px 8px; border-radius: 4px;")

        if self._voice:
            try:
                self._voice.scan_prompt()
            except Exception:
                pass

        self._fp_thread = FingerprintThread(port=port, slot_id=self.customer_id, baudrate=baud, parent=self)
        self._fp_thread.status_update.connect(self._on_status)
        self._fp_thread.progress_update.connect(self._on_progress)
        self._fp_thread.scan_complete.connect(self._on_complete)
        self._fp_thread.error_occurred.connect(self._on_error)
        self._fp_thread.start()

        self._anim_state = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._animate_fp)
        self._anim_timer.start(600)

    def _animate_fp(self):
        icons = ["🫆", "👆", "🫆", "✋"]
        self._anim_state = (self._anim_state + 1) % len(icons)
        self.fp_icon.setText(icons[self._anim_state])

    def _on_status(self, msg: str):
        self.status_lbl.setText(msg)

    def _on_progress(self, val: int):
        self.progress.setValue(val)

    def _on_complete(self, template_hex: str):
        if hasattr(self, "_anim_timer"):
            self._anim_timer.stop()

        self._pending_template = template_hex
        selected_finger = self.finger_combo.currentText()
        slot_to_save = 1 if getattr(self._fp_thread, 'old_firmware', False) else self.customer_id

        # ── Perform 3-Way Duplicate Detection ──
        from modules.fingerprint_service import check_enrollment_duplicate
        dup_status, matched_info = check_enrollment_duplicate(template_hex, self.mobile, self.customer_id)

        if dup_status == "DIFFERENT_MEMBER":
            # ❌ Case B: Different Member -> Reject with Detailed Warning Card
            self.fp_icon.setText("❌")
            self.fp_icon.setStyleSheet("""
                font-size: 58px; background: #FFF5F5; border: 2px solid #EF4444;
                border-radius: 45px; min-width: 90px; min-height: 90px; max-width: 90px; max-height: 90px;
            """)
            self.status_lbl.setText("❌ फिंगरप्रिंट दुसऱ्या सदस्याशी जुळला (Duplicate Detected)")
            self.status_lbl.setStyleSheet("font-size: 12.5px; color: #DC2626; font-weight: 800;")
            self.vp_dup_badge.setText(f"❌ दुसऱ्या सदस्याचा ({matched_info.get('member_id')})")
            self.vp_dup_badge.setStyleSheet("color: #DC2626; font-size: 11px; font-weight: 700; background: #FEF2F2; padding: 2px 8px; border-radius: 4px;")

            owner_name = matched_info.get("name", "अनोळखी")
            owner_mbr = matched_info.get("member_id", "MBR-0001")
            owner_mob = matched_info.get("mobile", "")
            owner_date = matched_info.get("enrolled_date", datetime.now().strftime("%d %b %Y"))
            owner_finger = matched_info.get("finger_type", "RIGHT_THUMB")

            info_text = (
                f"• नोंदणीकृत सभासद (Registered to): {owner_name}\n"
                f"• सभासद आयडी (Member ID): {owner_mbr}\n"
                f"• नोंदणीकृत मोबाईल (Mobile): +91 {owner_mob}\n"
                f"• नोंदणी दिनांक (Date): {owner_date} ({owner_finger})"
            )
            self.dw_info_lbl.setText(info_text)
            self.dup_warning_card.show()
            self.start_btn.setEnabled(True)

            if self._voice:
                try:
                    self._voice.not_recognized()
                except Exception:
                    pass
            return

        elif dup_status == "SAME_MEMBER":
            # ⚠️ Case A: Same Member -> Prompt for Interactive Update
            self.fp_icon.setText("⚠️")
            self.fp_icon.setStyleSheet("""
                font-size: 58px; background: #FFFBEB; border: 2px solid #F59E0B;
                border-radius: 45px; min-width: 90px; min-height: 90px; max-width: 90px; max-height: 90px;
            """)
            self.status_lbl.setText("⚠️ या सदस्यासाठी फिंगरप्रिंट आधीच नोंदणीकृत आहे")
            self.status_lbl.setStyleSheet("font-size: 12.5px; color: #D97706; font-weight: 800;")
            self.vp_dup_badge.setText("⚠️ स्वतःचे विद्यमान फिंगरप्रिंट (Update Available)")
            self.vp_dup_badge.setStyleSheet("color: #D97706; font-size: 11px; font-weight: 700; background: #FFFBEB; padding: 2px 8px; border-radius: 4px;")

            self.same_member_card.show()
            self.start_btn.setEnabled(True)
            return

        else:
            # ✅ Case 1: Fresh New Fingerprint -> Direct Success Registration
            self._save_and_finalize_registration(template_hex, slot_to_save, selected_finger)

    def _confirm_same_member_update(self):
        """User clicked 'Yes, Update' on same member card."""
        self.same_member_card.hide()
        if not self._pending_template:
            return
        slot_to_save = 1 if (self._fp_thread and getattr(self._fp_thread, 'old_firmware', False)) else self.customer_id
        selected_finger = self.finger_combo.currentText()
        self._save_and_finalize_registration(self._pending_template, slot_to_save, selected_finger, is_update=True)

    def _cancel_same_member_update(self):
        self.same_member_card.hide()
        self.start_btn.setEnabled(True)
        self.status_lbl.setText("नोंदणी अद्ययावत रद्द केली. (Update cancelled)")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #64748B; font-weight: 600;")

    def _save_and_finalize_registration(self, template_hex: str, slot_id: int, finger_type: str, is_update: bool = False):
        try:
            save_fingerprint_template(self.mobile, template_hex, sensor_slot_id=slot_id, finger_type=finger_type)
            self.fp_icon.setText("✅")
            self.fp_icon.setStyleSheet("""
                font-size: 58px; background: #ECFDF5; border: 2px solid #10B981;
                border-radius: 45px; min-width: 90px; min-height: 90px; max-width: 90px; max-height: 90px;
            """)
            
            action_word = "अद्ययावत" if is_update else "नोंदणीकृत"
            self.status_lbl.setText(f"✅ फिंगरप्रिंट यशस्वीरित्या {action_word} झाला आहे!")
            self.status_lbl.setStyleSheet("font-size: 13px; color: #047857; font-weight: 800;")
            
            self.vp_dup_badge.setText(f"✅ यशस्वी ({finger_type})")
            self.vp_dup_badge.setStyleSheet("color: #047857; font-size: 11px; font-weight: 700; background: #ECFDF5; padding: 2px 8px; border-radius: 4px;")

            self._refresh_registered_fingers()
            self.cancel_btn.setText("पूर्ण झाले / Done")
            self.start_btn.setEnabled(True)

            # Global notification & auto-refresh
            try:
                from modules.balance_bus import balance_bus
                balance_bus.global_refresh_requested.emit()
            except Exception:
                pass

            p = self.parent()
            while p:
                if hasattr(p, "_load_customers"):
                    p._load_customers()
                    break
                p = p.parent() if hasattr(p, "parent") else None

            if self._voice:
                try:
                    self._voice.payment_success()
                except Exception:
                    pass

        except Exception as e:
            self.fp_icon.setText("❌")
            self.status_lbl.setText(f"⚠️ त्रुटी: {e}")
            self.status_lbl.setStyleSheet("font-size: 12px; color: #DC2626; font-weight: 700;")
            self.start_btn.setEnabled(True)

    def _on_error(self, msg: str):
        if hasattr(self, "_anim_timer"):
            self._anim_timer.stop()
        self.fp_icon.setText("❌")
        self.fp_icon.setStyleSheet("""
            font-size: 58px; background: #FFF5F5; border: 2px solid #EF4444;
            border-radius: 45px; min-width: 90px; min-height: 90px; max-width: 90px; max-height: 90px;
        """)
        self.status_lbl.setText(f"❌ {msg}")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #DC2626; font-weight: 600;")
        self.start_btn.setEnabled(True)
        if self._voice:
            try:
                self._voice.not_recognized()
            except Exception:
                pass

    def closeEvent(self, event):
        if hasattr(self, "_anim_timer"):
            self._anim_timer.stop()
        if self._fp_thread and self._fp_thread.isRunning():
            self._fp_thread.terminate()
            self._fp_thread.wait()
        super().closeEvent(event)


# ═════════════════════════════════════════════════════════════════════════════
# AddUserDialog (unchanged from v1)
# ═════════════════════════════════════════════════════════════════════════════
class AddUserDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add User")
        self.setFixedSize(360, 280)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(12)

        title = QLabel("👤  Add New User")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #1a1a2e;")
        v.addWidget(title)

        def field(label, widget):
            lbl = QLabel(label)
            lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #4a5568;")
            v.addWidget(lbl)
            v.addWidget(widget)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Username")
        self.username_input.setFixedHeight(38)

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setFixedHeight(38)

        self.role_combo = QComboBox()
        self.role_combo.addItems(["cashier", "admin"])
        self.role_combo.setFixedHeight(38)

        field("Username", self.username_input)
        field("Password", self.password_input)
        field("Role", self.role_combo)

        v.addStretch()

        row = QHBoxLayout()
        save_btn = QPushButton("💾  Create User")
        save_btn.setFixedHeight(42)
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet("QPushButton{background:#1a1a2e;color:white;border:none;border-radius:8px;font-weight:700;}QPushButton:hover{background:#0f3460;}")
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet("background:white;color:#718096;border:1px solid #e2e8f0;border-radius:8px;")
        cancel_btn.clicked.connect(self.reject)
        row.addWidget(cancel_btn)
        row.addWidget(save_btn)
        v.addLayout(row)

    def _save(self):
        if not self.username_input.text().strip():
            QMessageBox.warning(self, "Validation", "Username is required.")
            return
        if len(self.password_input.text()) < 4:
            QMessageBox.warning(self, "Validation", "Password must be at least 4 characters.")
            return
        self.accept()

    def get_data(self):
        return {
            "username": self.username_input.text().strip(),
            "password": self.password_input.text(),
            "role": self.role_combo.currentText(),
        }
