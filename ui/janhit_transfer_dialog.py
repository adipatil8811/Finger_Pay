"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Maryadit, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Official Institutional Biometric Transfer Dialog (जनहित बचत खाते -> फिंगरपे वॉलेट)
==================================================================
Authorizes atomic internal transfers from Janhit Savings Account to
FingerPay Wallet strictly with registered biometric fingerprint verification.
Enforces 100% identity match against the account holder being debited.
"""

import os
import sys
import time
import subprocess
import platform
from datetime import datetime

from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QDoubleSpinBox, QProgressBar,
    QGridLayout, QStackedWidget, QSizePolicy, QApplication,
    QGraphicsDropShadowEffect
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QColor

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import modules.wallet_service as wallet_svc
from modules.balance_bus import balance_bus
from modules.fingerprint_payment import FingerprintPaymentWorker
from modules.voice import VoiceFeedback
from modules.invoice import generate_transfer_receipt
from modules.whatsapp_service import send_transfer_whatsapp_receipt

try:
    from config.settings import SERIAL_DEFAULT_PORT as DEFAULT_SERIAL_PORT, API_BASE_URL
except ImportError:
    DEFAULT_SERIAL_PORT = "COM5"
    API_BASE_URL = "http://127.0.0.1:5000"


_PRESETS = [100, 500, 1000, 2000, 5000]

_STYLE = """
QDialog {
    background-color: #FAF8F3;
    border-radius: 16px;
}

/* ── 1. Top Institutional Header ── */
QFrame#janhitHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:0.4 #7B1E1E, stop:1 #8E2323);
    border-top-left-radius: 16px;
    border-top-right-radius: 16px;
    border-bottom: 2.5px solid #D4AF37;
}

QLabel#headerTitle {
    color: #FFFFFF;
    font-size: 16.5px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
    letter-spacing: 0.2px;
}

QLabel#headerSubtitle {
    color: #F6E6B4;
    font-size: 11px;
    font-weight: 600;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
}

QLabel#headerBranch {
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    background: rgba(0, 0, 0, 0.25);
    padding: 4px 12px;
    border-radius: 6px;
    border: 1px solid rgba(212, 175, 55, 0.4);
}

QLabel#headerTime {
    color: #FFDF73;
    font-size: 10.5px;
    font-weight: 600;
}

/* ── 2. Card Container Frames ── */
QFrame.contentCard {
    background-color: #FFFFFF;
    border: 1.5px solid #E2D8C0;
    border-radius: 12px;
}

QLabel.sectionTitle {
    color: #1F3A5F;
    font-size: 14px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
}

/* ── 3. Search & Input Fields ── */
QLineEdit#searchInput {
    background-color: #FFFFFF;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    color: #0F172A;
    padding: 0 16px;
    font-size: 13.5px;
    font-weight: 600;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
    min-height: 48px;
    max-height: 48px;
}

QLineEdit#searchInput:focus {
    border: 2px solid #7B1E1E;
    background-color: #FFFDF9;
}

QPushButton#searchBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1F3A5F, stop:1 #132742);
    color: #FFFFFF;
    border: 1px solid #0F172A;
    border-radius: 8px;
    padding: 0 20px;
    font-size: 13.5px;
    font-weight: 700;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
    min-height: 48px;
    max-height: 48px;
}

QPushButton#searchBtn:hover {
    background: #132742;
}

/* ── 4. Member Profile Box ── */
QFrame#profileBox {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFDF9, stop:1 #FAF5E8);
    border: 1.5px solid #D4AF37;
    border-radius: 10px;
}

QLabel#avatarLabel {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1F3A5F, stop:1 #7B1E1E);
    color: #FFFFFF;
    font-size: 26px;
    border-radius: 28px;
    min-width: 56px;
    min-height: 56px;
    max-width: 56px;
    max-height: 56px;
}

QLabel#memberName {
    color: #1F3A5F;
    font-size: 16px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
}

QLabel#memberDetailText {
    color: #475569;
    font-size: 11.5px;
    font-weight: 600;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
}

QLabel.statusBadgeActive {
    background-color: #ECFDF5;
    color: #047857;
    font-size: 11px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 5px;
    border: 1px solid #A7F3D0;
}

QLabel.memberIdBadge {
    background-color: #1F3A5F;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 5px;
}

QLabel.biometricBadge {
    background-color: #EFF6FF;
    color: #1E40AF;
    font-size: 11px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 5px;
    border: 1px solid #BFDBFE;
}

/* ── 5. Dual Account Summary Cards ── */
QFrame#savingsAccountCard {
    background-color: #EFF6FF;
    border: 1.5px solid #93C5FD;
    border-radius: 10px;
}

QFrame#walletAccountCard {
    background-color: #ECFDF5;
    border: 1.5px solid #6EE7B7;
    border-radius: 10px;
}

QLabel#savCardTitle {
    color: #1E40AF;
    font-size: 12.5px;
    font-weight: 800;
}

QLabel#walCardTitle {
    color: #065F46;
    font-size: 12.5px;
    font-weight: 800;
}

QLabel#savBalText {
    color: #1E40AF;
    font-size: 22px;
    font-weight: 900;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
}

QLabel#walBalText {
    color: #047857;
    font-size: 22px;
    font-weight: 900;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
}

QLabel#accSubText {
    color: #64748B;
    font-size: 11px;
    font-weight: 600;
}

/* ── 6. Transfer Amount & Presets ── */
QDoubleSpinBox#amountSpinBox {
    background-color: #FFFFFF;
    border: 2px solid #CBD5E1;
    border-radius: 8px;
    color: #1F3A5F;
    padding: 0 14px;
    font-size: 24px;
    font-weight: 900;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
    min-height: 56px;
    max-height: 56px;
}

QDoubleSpinBox#amountSpinBox:focus {
    border: 2px solid #7B1E1E;
}

QPushButton.quickAmtBtn {
    background-color: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 0 6px;
    font-size: 13.5px;
    font-weight: 700;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
    min-height: 40px;
    max-height: 40px;
}

QPushButton.quickAmtBtn:hover {
    background-color: #7B1E1E;
    color: #FFFFFF;
    border-color: #7B1E1E;
}

/* ── 7. Balance Preview Card ── */
QFrame#balancePreviewCard {
    background: #FFFDF9;
    border: 1px solid #E2D8C0;
    border-radius: 8px;
}

QLabel#previewLabelKey {
    color: #64748B;
    font-size: 11px;
    font-weight: 600;
}

QLabel#previewLabelSavBefore {
    color: #7B1E1E;
    font-size: 13px;
    font-weight: 800;
}

QLabel#previewLabelWalBefore {
    color: #1F3A5F;
    font-size: 13px;
    font-weight: 800;
}

QLabel#previewLabelTrfAmt {
    color: #C96A1B;
    font-size: 13.5px;
    font-weight: 900;
}

QLabel#previewLabelSavAfter {
    color: #7B1E1E;
    font-size: 13px;
    font-weight: 800;
}

QLabel#previewLabelWalAfter {
    color: #047857;
    font-size: 13.5px;
    font-weight: 900;
}

/* ── 8. Action Buttons ── */
QPushButton#primaryTrfBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7B1E1E, stop:0.6 #8E2323, stop:1 #A12B2B);
    color: #FFFFFF;
    border: 1.5px solid #5E1414;
    border-radius: 10px;
    font-size: 15px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
    min-height: 52px;
    max-height: 52px;
}

QPushButton#primaryTrfBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:0.6 #7B1E1E, stop:1 #8E2323);
}

QPushButton#primaryTrfBtn:disabled {
    background: #CBD5E1;
    color: #94A3B8;
    border-color: #CBD5E1;
}

QPushButton#cancelBtn {
    background-color: #FFFFFF;
    color: #64748B;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    min-height: 42px;
    max-height: 42px;
}

QPushButton#cancelBtn:hover {
    background-color: #F1F5F9;
    color: #1E293B;
}

/* ── 9. Biometric Scanning View ── */
QFrame#scanCardFrame {
    background-color: #FFFFFF;
    border: 2px solid #D4AF37;
    border-radius: 14px;
}

QLabel#scanPromptMarathi {
    color: #7B1E1E;
    font-size: 18px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
}

QLabel#scanPromptEnglish {
    color: #4A5568;
    font-size: 13px;
    font-weight: 600;
}

QLabel#scanStatusLive {
    color: #1F3A5F;
    font-size: 13.5px;
    font-weight: 700;
}

/* ── 10. Success View ── */
QFrame#successCardFrame {
    background-color: #FFFFFF;
    border: 2px solid #10B981;
    border-radius: 14px;
}

QLabel#successTitleMarathi {
    color: #059669;
    font-size: 21px;
    font-weight: 800;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
}

QLabel#successAmountBig {
    color: #1F3A5F;
    font-size: 28px;
    font-weight: 900;
    font-family: 'Poppins', 'Segoe UI', sans-serif;
}

QFrame#successDetailsBox {
    background: #FAF6EB;
    border: 1px solid #D5C9AC;
    border-radius: 8px;
}

QPushButton#receiptActionBtn {
    background-color: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    min-height: 44px;
    max-height: 44px;
}

QPushButton#receiptActionBtn:hover {
    background-color: #EFF6FF;
    border-color: #93C5FD;
}

QPushButton#doneActionBtn {
    background: #059669;
    color: #FFFFFF;
    border: 1px solid #047857;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 800;
    min-height: 44px;
    max-height: 44px;
}

QPushButton#doneActionBtn:hover {
    background: #047857;
}

/* ── 11. Security Footer ── */
QLabel#securityFooterNotice {
    color: #7B1E1E;
    font-size: 10.5px;
    font-weight: 700;
    font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', 'Segoe UI', sans-serif;
}
"""


class JanhitTransferDialog(QDialog):
    """
    Janhit Internal Savings Account to FingerPay Wallet Transfer Dialog.
    Redesigned cooperative banking interface enforcing biometric fingerprint verification
    strictly matched to the account holder being debited.
    """

    transfer_completed = pyqtSignal(dict)

    def __init__(self, prefill_mobile: str = "", serial_port: str = None, parent=None):
        # Always resolve to top-level window as parent if available
        resolved_parent = parent.window() if (parent and hasattr(parent, "window")) else parent
        super().__init__(resolved_parent)

        self.setWindowTitle("जनहित बचत खात्यातून फिंगरपे वॉलेटमध्ये निधी भरा / Janhit Biometric Transfer")
        self.setFixedSize(760, 780)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint | Qt.WindowTitleHint | Qt.MSWindowsFixedSizeDialogHint)
        self.setModal(True)
        self.setWindowModality(Qt.ApplicationModal)
        self.setStyleSheet(_STYLE)

        self._port = serial_port or getattr(resolved_parent, "_serial", None) or DEFAULT_SERIAL_PORT
        self.member_summary = None
        self._voice = VoiceFeedback()
        self._prefill_mobile = prefill_mobile
        self._worker = None
        self._transfer_result = None
        self._generated_pdf_path = ""

        # UI Animation & Repeat Voice Timers
        self._pulse_idx = 0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._pulse_scan_icon)

        self._repeat_voice_timer = QTimer(self)
        self._repeat_voice_timer.timeout.connect(self._on_repeat_voice_prompt)

        self._build_ui()

        # Connect to real-time global balance updates
        balance_bus.balance_updated.connect(self._on_external_balance_update)

        if prefill_mobile:
            self.search_input.setText(str(prefill_mobile).strip())
            self._lookup_member()

    def showEvent(self, event):
        super().showEvent(event)
        self._center_on_parent()

    def _center_on_parent(self):
        """Center the dialog exactly over the parent application window."""
        target = self.parent()
        if target and hasattr(target, "window"):
            target = target.window()
        else:
            target = QApplication.activeWindow()

        if target and target.isVisible():
            parent_rect = target.frameGeometry() if hasattr(target, "frameGeometry") else target.geometry()
            geo = self.frameGeometry()
            geo.moveCenter(parent_rect.center())
            self.move(max(10, geo.topLeft().x()), max(10, geo.topLeft().y()))
        else:
            screen = QApplication.primaryScreen()
            if screen:
                screen_rect = screen.availableGeometry()
                geo = self.frameGeometry()
                geo.moveCenter(screen_rect.center())
                self.move(max(10, geo.topLeft().x()), max(10, geo.topLeft().y()))

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── 1. Top Institutional Banking Header ───────────────────────────────
        header = QFrame()
        header.setObjectName("janhitHeader")
        header.setFixedHeight(84)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(24, 12, 24, 12)
        h_layout.setSpacing(14)

        # Left: Bank Crest & Titles
        left_h = QVBoxLayout()
        left_h.setSpacing(2)
        left_h.setAlignment(Qt.AlignVCenter)

        title_lbl = QLabel("🏛️  जनहित बचत खात्यातून फिंगरपे वॉलेटमध्ये निधी भरा")
        title_lbl.setObjectName("headerTitle")
        sub_title_lbl = QLabel("Transfer from Janhit Savings Account to FingerPay Wallet")
        sub_title_lbl.setObjectName("headerSubtitle")
        left_h.addWidget(title_lbl)
        left_h.addWidget(sub_title_lbl)
        h_layout.addLayout(left_h, 1)

        # Right: Branch & Date/Time Badge
        right_h = QVBoxLayout()
        right_h.setSpacing(3)
        right_h.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        branch_badge = QLabel("📍 येरमाळा (Yermala)")
        branch_badge.setObjectName("headerBranch")
        branch_badge.setAlignment(Qt.AlignCenter)

        now_str = datetime.now().strftime("%d %b %Y | %I:%M %p")
        time_badge = QLabel(f"🕒 {now_str}")
        time_badge.setObjectName("headerTime")
        time_badge.setAlignment(Qt.AlignRight)

        right_h.addWidget(branch_badge)
        right_h.addWidget(time_badge)
        h_layout.addLayout(right_h)

        root.addWidget(header)

        # ── 2. Central Stacked Content Widget ─────────────────────────────────
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Page 0: Main Transfer Form View
        self.form_page = self._create_form_page()
        self.stack.addWidget(self.form_page)

        # Page 1: Biometric Verification View
        self.scan_page = self._create_scan_page()
        self.stack.addWidget(self.scan_page)

        # Page 2: Transfer Success Receipt View
        self.success_page = self._create_success_page()
        self.stack.addWidget(self.success_page)

        root.addWidget(self.stack, 1)

        # ── 3. Bottom Security Notice ─────────────────────────────────────────
        footer = QFrame()
        footer.setFixedHeight(32)
        footer.setStyleSheet("background-color: #FAF8F3; border-bottom-left-radius: 16px; border-bottom-right-radius: 16px;")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 2, 20, 6)
        f_lay.setAlignment(Qt.AlignCenter)

        sec_lbl = QLabel("🛡️ ही रक्कम वर्ग प्रक्रिया नोंदणीकृत फिंगरप्रिंट पडताळणीनंतरच पूर्ण करण्यात आली आहे.")
        sec_lbl.setObjectName("securityFooterNotice")
        sec_lbl.setAlignment(Qt.AlignCenter)
        f_lay.addWidget(sec_lbl)
        root.addWidget(footer)

    # ═════════════════════════════════════════════════════════════════════════
    # PAGE 0: Transfer Form View
    # ═════════════════════════════════════════════════════════════════════════
    def _create_form_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        # ── Card 1: Section 1: Member Verification (१. सभासद शोधा) ───────────
        find_card = QFrame()
        find_card.setProperty("class", "contentCard")
        fc_layout = QVBoxLayout(find_card)
        fc_layout.setContentsMargins(20, 14, 20, 14)
        fc_layout.setSpacing(12)

        s1_title = QLabel("१. सभासद शोधा / Find Member")
        s1_title.setProperty("class", "sectionTitle")
        fc_layout.addWidget(s1_title)

        # Search Bar: 70% input, 30% button (height: 48px)
        search_row = QHBoxLayout()
        search_row.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("searchInput")
        self.search_input.setPlaceholderText("१० अंकी मोबाईल क्र. / खाते क्र. / सभासद आयडी (उदा. 9209601901)")
        self.search_input.returnPressed.connect(self._lookup_member)

        self.search_btn = QPushButton("🔍  शोधा / Find")
        self.search_btn.setObjectName("searchBtn")
        self.search_btn.setCursor(Qt.PointingHandCursor)
        self.search_btn.clicked.connect(self._lookup_member)

        search_row.addWidget(self.search_input, 7)
        search_row.addWidget(self.search_btn, 3)
        fc_layout.addLayout(search_row)

        # Member Profile Card (Structured & Aligned)
        self.profile_box = QFrame()
        self.profile_box.setObjectName("profileBox")
        self.profile_box.hide()

        pb_layout = QVBoxLayout(self.profile_box)
        pb_layout.setContentsMargins(14, 12, 14, 12)
        pb_layout.setSpacing(10)

        # Profile details header row
        p_row = QHBoxLayout()
        p_row.setSpacing(14)
        p_row.setAlignment(Qt.AlignVCenter)

        self.avatar_lbl = QLabel("👤")
        self.avatar_lbl.setObjectName("avatarLabel")
        self.avatar_lbl.setAlignment(Qt.AlignCenter)
        p_row.addWidget(self.avatar_lbl)

        # Center Column: Name, ID, Account No, Mobile, Status
        center_info = QVBoxLayout()
        center_info.setSpacing(4)

        name_badge_row = QHBoxLayout()
        name_badge_row.setSpacing(8)
        self.name_lbl = QLabel("सभासद नाव")
        self.name_lbl.setObjectName("memberName")
        self.id_badge = QLabel("MBR-0000")
        self.id_badge.setProperty("class", "memberIdBadge")
        name_badge_row.addWidget(self.name_lbl)
        name_badge_row.addWidget(self.id_badge)
        name_badge_row.addStretch()
        center_info.addLayout(name_badge_row)

        # Sub details
        details_line = QHBoxLayout()
        details_line.setSpacing(10)

        self.acc_no_lbl = QLabel("खाते: SB-000000")
        self.acc_no_lbl.setObjectName("memberDetailText")
        self.mobile_lbl = QLabel("+91 0000000000")
        self.mobile_lbl.setObjectName("memberDetailText")
        self.status_lbl = QLabel("स्थिती: ✅ सक्रिय (Active)")
        self.status_lbl.setObjectName("memberDetailText")

        details_line.addWidget(self.acc_no_lbl)
        details_line.addWidget(QLabel("•"))
        details_line.addWidget(self.mobile_lbl)
        details_line.addWidget(QLabel("•"))
        details_line.addWidget(self.status_lbl)
        details_line.addStretch()
        center_info.addLayout(details_line)

        p_row.addLayout(center_info, 1)

        # Right Column: Verified & Biometric Indicators
        right_badges = QVBoxLayout()
        right_badges.setSpacing(5)
        right_badges.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.verified_badge = QLabel("🛡️ प्रमाणित")
        self.verified_badge.setProperty("class", "statusBadgeActive")
        self.fp_badge = QLabel("🫆 बायोमेट्रिक: नोंदणीकृत")
        self.fp_badge.setProperty("class", "biometricBadge")

        right_badges.addWidget(self.verified_badge)
        right_badges.addWidget(self.fp_badge)
        p_row.addLayout(right_badges)

        pb_layout.addLayout(p_row)

        # Dual Account Summary Cards (Equal Width & Height)
        dual_cards = QHBoxLayout()
        dual_cards.setSpacing(12)

        # Left Card: Janhit Savings Account
        self.sav_card = QFrame()
        self.sav_card.setObjectName("savingsAccountCard")
        self.sav_card.setFixedHeight(92)
        sc_lay = QVBoxLayout(self.sav_card)
        sc_lay.setContentsMargins(14, 10, 14, 10)
        sc_lay.setSpacing(2)

        sc_title = QLabel("💳 जनहित बचत खाते (Savings Account)")
        sc_title.setObjectName("savCardTitle")
        self.sav_bal_val = QLabel("₹0.00")
        self.sav_bal_val.setObjectName("savBalText")
        self.sav_sub_val = QLabel("उपलब्ध शिल्लक: ₹0.00 · SAVINGS")
        self.sav_sub_val.setObjectName("accSubText")

        sc_lay.addWidget(sc_title)
        sc_lay.addWidget(self.sav_bal_val)
        sc_lay.addWidget(self.sav_sub_val)
        dual_cards.addWidget(self.sav_card, 1)

        # Right Card: FingerPay Wallet
        self.wal_card = QFrame()
        self.wal_card.setObjectName("walletAccountCard")
        self.wal_card.setFixedHeight(92)
        wc_lay = QVBoxLayout(self.wal_card)
        wc_lay.setContentsMargins(14, 10, 14, 10)
        wc_lay.setSpacing(2)

        wc_title = QLabel("🫆 फिंगरपे बायोमेट्रिक वॉलेट (FingerPay Wallet)")
        wc_title.setObjectName("walCardTitle")
        self.wal_bal_val = QLabel("₹0.00")
        self.wal_bal_val.setObjectName("walBalText")
        self.wal_sub_val = QLabel("स्थिती: सक्रिय · झटपट बायोमेट्रिक")
        self.wal_sub_val.setObjectName("accSubText")

        wc_lay.addWidget(wc_title)
        wc_lay.addWidget(self.wal_bal_val)
        wc_lay.addWidget(self.wal_sub_val)
        dual_cards.addWidget(self.wal_card, 1)

        pb_layout.addLayout(dual_cards)
        fc_layout.addWidget(self.profile_box)
        layout.addWidget(find_card)

        # ── Card 2: Section 2: Transfer Amount (२. रक्कम) ─────────────────────
        amt_card = QFrame()
        amt_card.setProperty("class", "contentCard")
        ac_layout = QVBoxLayout(amt_card)
        ac_layout.setContentsMargins(20, 14, 20, 14)
        ac_layout.setSpacing(12)

        s2_title = QLabel("२. निधी वर्ग करावयाची रक्कम / Transfer Amount")
        s2_title.setProperty("class", "sectionTitle")
        ac_layout.addWidget(s2_title)

        # Large Amount SpinBox (height: 56px, centered)
        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setObjectName("amountSpinBox")
        self.amount_spin.setRange(1, 50000)
        self.amount_spin.setValue(500)
        self.amount_spin.setPrefix("₹ ")
        self.amount_spin.setDecimals(2)
        self.amount_spin.setAlignment(Qt.AlignCenter)
        self.amount_spin.setFixedHeight(56)
        self.amount_spin.valueChanged.connect(self._update_preview_card)
        ac_layout.addWidget(self.amount_spin)

        # Quick Preset Buttons (5-column equal grid)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(10)
        for val in _PRESETS:
            btn = QPushButton(f"₹{val:,}")
            btn.setProperty("class", "quickAmtBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, v=val: self.amount_spin.setValue(v))
            preset_row.addWidget(btn, 1)
        ac_layout.addLayout(preset_row)

        # Balance Preview Card
        self.preview_card = QFrame()
        self.preview_card.setObjectName("balancePreviewCard")
        pr_lay = QGridLayout(self.preview_card)
        pr_lay.setContentsMargins(14, 10, 14, 10)
        pr_lay.setHorizontalSpacing(14)
        pr_lay.setVerticalSpacing(3)

        # Headers
        pr_lay.addWidget(QLabel("बचत पूर्वी (Sav Before):"), 0, 0, Qt.AlignCenter)
        pr_lay.addWidget(QLabel("वॉलेट पूर्वी (Wal Before):"), 0, 1, Qt.AlignCenter)
        pr_lay.addWidget(QLabel("वर्ग रक्कम (Transfer):"), 0, 2, Qt.AlignCenter)
        pr_lay.addWidget(QLabel("बचत शिल्लक (Sav After):"), 0, 3, Qt.AlignCenter)
        pr_lay.addWidget(QLabel("वॉलेट शिल्लक (Wal After):"), 0, 4, Qt.AlignCenter)

        for col in range(5):
            lbl = pr_lay.itemAtPosition(0, col).widget()
            lbl.setObjectName("previewLabelKey")

        # Values
        self.prev_sav_b = QLabel("₹0.00")
        self.prev_sav_b.setObjectName("previewLabelSavBefore")
        self.prev_wal_b = QLabel("₹0.00")
        self.prev_wal_b.setObjectName("previewLabelWalBefore")
        self.prev_amt = QLabel("₹500.00")
        self.prev_amt.setObjectName("previewLabelTrfAmt")
        self.prev_sav_a = QLabel("₹0.00")
        self.prev_sav_a.setObjectName("previewLabelSavAfter")
        self.prev_wal_a = QLabel("₹0.00")
        self.prev_wal_a.setObjectName("previewLabelWalAfter")

        for col, widget in enumerate([self.prev_sav_b, self.prev_wal_b, self.prev_amt, self.prev_sav_a, self.prev_wal_a]):
            widget.setAlignment(Qt.AlignCenter)
            pr_lay.addWidget(widget, 1, col)

        ac_layout.addWidget(self.preview_card)
        layout.addWidget(amt_card)

        # ── Form Action Buttons ───────────────────────────────────────────────
        btn_box = QVBoxLayout()
        btn_box.setSpacing(10)

        self.transfer_btn = QPushButton("🫆  बायोमेट्रिक प्रमाणीकरण करून वर्ग करा / Authorize & Transfer")
        self.transfer_btn.setObjectName("primaryTrfBtn")
        self.transfer_btn.setCursor(Qt.PointingHandCursor)
        self.transfer_btn.setEnabled(False)
        self.transfer_btn.clicked.connect(self._start_biometric_verification)
        btn_box.addWidget(self.transfer_btn)

        cancel_btn = QPushButton("रद्द करा / Cancel")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        layout.addLayout(btn_box)
        layout.addStretch()
        return page

    # ═════════════════════════════════════════════════════════════════════════
    # PAGE 1: Biometric Verification View (Scanner Animation & Enforcement)
    # ═════════════════════════════════════════════════════════════════════════
    def _create_scan_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setAlignment(Qt.AlignCenter)

        self.scan_card = QFrame()
        self.scan_card.setObjectName("scanCardFrame")
        self.scan_card.setFixedSize(620, 540)

        sc_lay = QVBoxLayout(self.scan_card)
        sc_lay.setContentsMargins(28, 28, 28, 28)
        sc_lay.setSpacing(14)
        sc_lay.setAlignment(Qt.AlignCenter)

        # Title & Account Info
        self.scan_target_member_lbl = QLabel("सभासद: —")
        self.scan_target_member_lbl.setStyleSheet("color: #1F3A5F; font-size: 16px; font-weight: 800;")
        self.scan_target_member_lbl.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.scan_target_member_lbl)

        self.scan_target_amt_lbl = QLabel("वर्ग रक्कम: ₹0.00")
        self.scan_target_amt_lbl.setStyleSheet("color: #C96A1B; font-size: 20px; font-weight: 900;")
        self.scan_target_amt_lbl.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.scan_target_amt_lbl)

        # Pulsing Fingerprint Icon
        self.fp_anim_icon = QLabel("🫆")
        self.fp_anim_icon.setAlignment(Qt.AlignCenter)
        self.fp_anim_icon.setStyleSheet("""
            font-size: 80px;
            background: #FFFDF7;
            border: 3px solid #D4AF37;
            border-radius: 70px;
            min-width: 140px;
            min-height: 140px;
            max-width: 140px;
            max-height: 140px;
        """)
        sc_lay.addWidget(self.fp_anim_icon, 0, Qt.AlignCenter)

        # Marathi Prompt (Exact requested format)
        self.scan_prompt_mr = QLabel("कृपया आपले फिंगरप्रिंट नोंदवा.")
        self.scan_prompt_mr.setObjectName("scanPromptMarathi")
        self.scan_prompt_mr.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.scan_prompt_mr)

        # English Subtitle
        self.scan_prompt_en = QLabel("Place the account holder's registered finger firmly on the sensor...")
        self.scan_prompt_en.setObjectName("scanPromptEnglish")
        self.scan_prompt_en.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.scan_prompt_en)

        # Live Worker Status Text
        self.scan_status_live = QLabel("🔌  Connecting to ESP32 Fingerprint Sensor...")
        self.scan_status_live.setObjectName("scanStatusLive")
        self.scan_status_live.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.scan_status_live)

        # Progress bar
        self.scan_progress = QProgressBar()
        self.scan_progress.setFixedHeight(6)
        self.scan_progress.setTextVisible(False)
        self.scan_progress.setRange(0, 0)  # Indeterminate
        self.scan_progress.setStyleSheet("QProgressBar::chunk { background-color: #7B1E1E; border-radius: 3px; }")
        sc_lay.addWidget(self.scan_progress)

        # Cancel / Back Button
        self.scan_cancel_btn = QPushButton("रद्द करा / Back")
        self.scan_cancel_btn.setObjectName("cancelBtn")
        self.scan_cancel_btn.setFixedWidth(200)
        self.scan_cancel_btn.setCursor(Qt.PointingHandCursor)
        self.scan_cancel_btn.clicked.connect(self._abort_scan_to_form)
        sc_lay.addWidget(self.scan_cancel_btn, 0, Qt.AlignCenter)

        outer.addWidget(self.scan_card, 0, Qt.AlignCenter)
        return page

    # ═════════════════════════════════════════════════════════════════════════
    # PAGE 2: Transfer Success Receipt View
    # ═════════════════════════════════════════════════════════════════════════
    def _create_success_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setAlignment(Qt.AlignCenter)

        self.success_card = QFrame()
        self.success_card.setObjectName("successCardFrame")
        self.success_card.setFixedSize(660, 600)

        sc_lay = QVBoxLayout(self.success_card)
        sc_lay.setContentsMargins(24, 18, 24, 18)
        sc_lay.setSpacing(12)

        # Success Icon & Header
        top_suc = QHBoxLayout()
        top_suc.setSpacing(10)
        top_suc.setAlignment(Qt.AlignCenter)

        suc_icon = QLabel("✅")
        suc_icon.setStyleSheet("font-size: 30px;")
        suc_title = QLabel("व्यवहार यशस्वी / Transfer Successful")
        suc_title.setObjectName("successTitleMarathi")

        top_suc.addWidget(suc_icon)
        top_suc.addWidget(suc_title)
        sc_lay.addLayout(top_suc)

        # Large Amount
        self.suc_amt_lbl = QLabel("₹ 0.00")
        self.suc_amt_lbl.setObjectName("successAmountBig")
        self.suc_amt_lbl.setAlignment(Qt.AlignCenter)
        sc_lay.addWidget(self.suc_amt_lbl)

        # Institutional Receipt Details Box
        self.details_box = QFrame()
        self.details_box.setObjectName("successDetailsBox")
        grid = QGridLayout(self.details_box)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(7)

        def _row(row_idx, k_mr, k_en, val_widget):
            key_lbl = QLabel(f"{k_mr} ({k_en}):")
            key_lbl.setStyleSheet("color: #64748B; font-size: 11.5px; font-weight: 700;")
            val_widget.setStyleSheet("color: #1F3A5F; font-size: 12px; font-weight: 800;")
            grid.addWidget(key_lbl, row_idx, 0)
            grid.addWidget(val_widget, row_idx, 1)

        self.suc_name = QLabel("—")
        self.suc_mem_id = QLabel("—")
        self.suc_sav_acc = QLabel("—")
        self.suc_wal_id = QLabel("—")
        self.suc_txn_id = QLabel("—")
        self.suc_sav_bal = QLabel("—")
        self.suc_wal_bal = QLabel("—")
        self.suc_datetime = QLabel("—")
        self.suc_security = QLabel("🛡️ Authorized by Registered Biometric Identity")
        self.suc_security.setStyleSheet("color: #047857; font-size: 12px; font-weight: 800;")

        _row(0, "सभासद नाव", "Customer Name", self.suc_name)
        _row(1, "सभासद आयडी", "Member ID", self.suc_mem_id)
        _row(2, "बचत खाते क्र.", "Savings Account", self.suc_sav_acc)
        _row(3, "फिंगरपे वॉलेट क्र.", "Wallet Number", self.suc_wal_id)
        _row(4, "व्यवहार संदर्भ क्र.", "Transaction ID", self.suc_txn_id)
        _row(5, "बचत शिल्लक", "Savings Balance", self.suc_sav_bal)
        _row(6, "वॉलेट शिल्लक", "Wallet Balance", self.suc_wal_bal)
        _row(7, "दिनांक व वेळ", "Date & Time", self.suc_datetime)
        _row(8, "सुरक्षा प्रमाणीकरण", "Security Auth", self.suc_security)

        sc_lay.addWidget(self.details_box)

        # Action Buttons: Print Receipt | WhatsApp Receipt | Done
        act_row = QHBoxLayout()
        act_row.setSpacing(12)

        self.print_pdf_btn = QPushButton("🧾  पावती पहा / Print PDF")
        self.print_pdf_btn.setObjectName("receiptActionBtn")
        self.print_pdf_btn.setCursor(Qt.PointingHandCursor)
        self.print_pdf_btn.clicked.connect(self._open_pdf_receipt)

        self.whatsapp_btn = QPushButton("💬  WhatsApp पावती")
        self.whatsapp_btn.setObjectName("receiptActionBtn")
        self.whatsapp_btn.setCursor(Qt.PointingHandCursor)
        self.whatsapp_btn.clicked.connect(self._dispatch_whatsapp_receipt)

        self.done_btn = QPushButton("✅  पूर्ण झाले / Done")
        self.done_btn.setObjectName("doneActionBtn")
        self.done_btn.setCursor(Qt.PointingHandCursor)
        self.done_btn.clicked.connect(self.accept)

        act_row.addWidget(self.print_pdf_btn, 1)
        act_row.addWidget(self.whatsapp_btn, 1)
        act_row.addWidget(self.done_btn, 1)
        sc_lay.addLayout(act_row)

        outer.addWidget(self.success_card, 0, Qt.AlignCenter)
        return page

    # ═════════════════════════════════════════════════════════════════════════
    # Member Lookup & Real-Time Balance Preview
    # ═════════════════════════════════════════════════════════════════════════
    def _lookup_member(self):
        query = self.search_input.text().strip()
        if not query:
            QMessageBox.warning(self, "आवश्यक", "कृपया सभासदाचा १० अंकी मोबाईल किंवा खाते क्रमांक प्रविष्ट करा.")
            return

        summary = wallet_svc.get_member_banking_summary(query)
        if not summary:
            self.profile_box.hide()
            self.transfer_btn.setEnabled(False)
            QMessageBox.warning(
                self, "नोंद आढळली नाही",
                f"'{query}' साठी जनहित पतसंस्थेचे सभासद खाते आढळले नाही.\n\n"
                "कृपया प्रथम संस्था प्रशासनात सभासद नोंदणी करा."
            )
            return

        self.member_summary = summary
        self.name_lbl.setText(summary.get("full_name", "सभासद"))
        self.id_badge.setText(summary.get("member_id", f"MBR-{summary.get('id', 1):04d}"))
        self.acc_no_lbl.setText(f"खाते: {summary.get('account_number', 'SB-000000')}")
        self.mobile_lbl.setText(f"+91 {summary.get('mobile', '')}")
        self.sav_bal_val.setText(f"₹{summary.get('savings_balance', 0.0):,.2f}")
        self.sav_sub_val.setText(f"उपलब्ध: ₹{summary.get('savings_balance', 0.0):,.2f} · SAVINGS")
        self.wal_bal_val.setText(f"₹{summary.get('wallet_balance', 0.0):,.2f}")

        # Biometric enrolled indicator
        if summary.get("fingerprint_enrolled"):
            self.fp_badge.setText("🫆 बायोमेट्रिक: नोंदणीकृत")
            self.fp_badge.setStyleSheet("background-color: #ECFDF5; color: #047857; border: 1px solid #A7F3D0;")
        else:
            self.fp_badge.setText("⚠️ बायोमेट्रिक: अपूर्ण")
            self.fp_badge.setStyleSheet("background-color: #FFF5F5; color: #DC2626; border: 1px solid #FECACA;")

        self.profile_box.show()
        self.transfer_btn.setEnabled(True)
        self._update_preview_card()

    def _update_preview_card(self):
        if not self.member_summary:
            return
        amt = self.amount_spin.value()
        sav = float(self.member_summary.get("savings_balance", 0.0))
        wal = float(self.member_summary.get("wallet_balance", 0.0))
        new_sav = max(0.0, sav - amt)
        new_wal = wal + amt

        self.prev_sav_b.setText(f"₹{sav:,.2f}")
        self.prev_wal_b.setText(f"₹{wal:,.2f}")
        self.prev_amt.setText(f"₹{amt:,.2f}")
        self.prev_sav_a.setText(f"₹{new_sav:,.2f}")
        self.prev_wal_a.setText(f"₹{new_wal:,.2f}")

    # ═════════════════════════════════════════════════════════════════════════
    # Biometric Verification Workflow & Strict Identity Enforcement
    # ═════════════════════════════════════════════════════════════════════════
    def _start_biometric_verification(self):
        if not self.member_summary:
            return

        amt = self.amount_spin.value()
        sav_bal = float(self.member_summary.get("savings_balance", 0.0))

        if sav_bal < amt:
            QMessageBox.warning(
                self, "अपुरी शिल्लक / Insufficient Balance",
                f"जनहित बचत खात्यात अपुरी शिल्लक आहे.\n\n"
                f"उपलब्ध बचत शिल्लक: ₹{sav_bal:,.2f}\n"
                f"मागितलेली रक्कम: ₹{amt:,.2f}"
            )
            return

        # Ensure parent billing serial is suspended to free COM port
        try:
            p = self.parent()
            while p:
                if hasattr(p, "billing_screen") and hasattr(p.billing_screen, "suspend_serial"):
                    p.billing_screen.suspend_serial()
                    break
                if hasattr(p, "suspend_serial"):
                    p.suspend_serial()
                    break
                p = p.parent() if hasattr(p, "parent") else None
        except Exception:
            pass

        # Switch to Scan Page
        self.scan_target_member_lbl.setText(f"खातेधारक: {self.member_summary.get('full_name')} ({self.member_summary.get('member_id')})")
        self.scan_target_amt_lbl.setText(f"वर्ग करावयाची रक्कम: ₹{amt:,.2f}")
        self.scan_prompt_mr.setText("कृपया आपले फिंगरप्रिंट नोंदवा.")
        self.scan_prompt_mr.setStyleSheet("color: #7B1E1E; font-size: 18px; font-weight: 800;")
        self.scan_status_live.setText("🔌  Connecting to ESP32 Fingerprint Sensor...")
        self.stack.setCurrentIndex(1)

        # Pulse animation
        self._pulse_idx = 0
        self._pulse_timer.start(600)

        # Marathi Female Voice Prompt: "कृपया आपले फिंगरप्रिंट नोंदवा."
        try:
            self._voice.scan_prompt()
        except Exception:
            pass

        # 5-second polite repeat timer
        self._repeat_voice_timer.stop()
        self._repeat_voice_timer.start(5000)

        # Start Background FingerprintPaymentWorker
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker.wait()

        self._worker = FingerprintPaymentWorker(
            serial_port  = self._port,
            api_base_url = API_BASE_URL,
            timeout_sec  = 15,
        )
        self._worker.match_found.connect(self._on_fingerprint_match_found)
        self._worker.no_match.connect(self._on_fingerprint_no_match)
        self._worker.low_confidence.connect(self._on_fingerprint_low_confidence)
        self._worker.scan_error.connect(self._on_fingerprint_scan_error)
        self._worker.status_update.connect(self._on_fingerprint_status_update)
        self._worker.start()

    def _pulse_scan_icon(self):
        icons = ["🫆", "👆", "🫆", "✋"]
        self._pulse_idx = (self._pulse_idx + 1) % len(icons)
        self.fp_anim_icon.setText(icons[self._pulse_idx])

    def _on_repeat_voice_prompt(self):
        if self.stack.currentIndex() == 1 and not self._transfer_result:
            self.scan_prompt_mr.setText("कृपया आपले फिंगरप्रिंट पुन्हा नोंदवा.")
            try:
                self._voice.scan_repeat()
            except Exception:
                pass

    def _on_fingerprint_status_update(self, msg: str):
        self.scan_status_live.setText(msg)

    # ── CRITICAL SECURITY VALIDATION ──────────────────────────────────────────
    def _on_fingerprint_match_found(self, matched_customer: dict):
        """
        Enforce Strict Account Holder Identity Match:
        The matched fingerprint MUST strictly belong to the searched member.
        """
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()

        searched_cid = int(self.member_summary.get("id") or 0)
        searched_mob = str(self.member_summary.get("mobile", "")).strip()

        matched_cid = int(matched_customer.get("id") or matched_customer.get("customer_id") or 0)
        matched_mob = str(matched_customer.get("mobile", "")).strip()
        matched_name = matched_customer.get("name", "अनोळखी")

        # Check exact ID or verified mobile match
        is_same_account_holder = (
            (searched_cid > 0 and matched_cid > 0 and searched_cid == matched_cid) or
            (searched_mob and matched_mob and searched_mob == matched_mob)
        )

        if not is_same_account_holder:
            # ❌ SECURITY REJECTION: Wrong finger placed!
            print(f"[SECURITY] Biometric transfer REJECTED: Searched={searched_cid} ({searched_mob}), Matched={matched_cid} ({matched_mob} - {matched_name})")
            self.fp_anim_icon.setText("❌")
            self.fp_anim_icon.setStyleSheet("""
                font-size: 80px; background: #FFF5F5; border: 3px solid #EF4444;
                border-radius: 70px; min-width: 140px; min-height: 140px; max-width: 140px; max-height: 140px;
            """)
            self.scan_prompt_mr.setText("फिंगरप्रिंट या खात्याशी जुळत नाही.")
            self.scan_prompt_mr.setStyleSheet("color: #DC2626; font-size: 18px; font-weight: 800;")
            self.scan_status_live.setText(f"⚠️ सुरक्षा कारणास्तव व्यवहार नाकारला (ठसा '{matched_name}' या सभासदाचा आहे)")
            
            try:
                self._voice.not_recognized()
            except Exception:
                pass

            QMessageBox.critical(
                self,
                "बायोमेट्रिक जुळणी अयशस्वी / Identity Mismatch",
                "❌ फिंगरप्रिंट या खात्याशी जुळत नाही!\n\n"
                "सुरक्षा कारणास्तव व्यवहार नाकारला आहे.\n"
                "केवळ ज्या सभासदाचे बचत खाते आहे, त्यांच्याच नोंदणीकृत बोटाचा ठसा निधी वर्ग करण्यासाठी ग्राह्य धरला जाईल.\n\n"
                "(The placed fingerprint belongs to another member and does not match the account holder.)"
            )
            return

        # ✅ IDENTITY VERIFIED: Same account holder confirmed!
        self.fp_anim_icon.setText("⚡")
        self.scan_status_live.setText("✅ फिंगरप्रिंट पडताळणी यशस्वी! खात्यातून रक्कम वर्ग केली जात आहे...")

        amt = self.amount_spin.value()
        res = wallet_svc.transfer_from_janhit_account(searched_cid, amt, auth_method="BIOMETRIC_FINGERPRINT")

        if res.get("success"):
            self._transfer_result = res
            self._on_transfer_success(res)
        else:
            self.fp_anim_icon.setText("❌")
            err_msg = res.get("message", "वर्ग प्रक्रिया अयशस्वी.")
            self.scan_status_live.setText(f"❌ {err_msg}")
            QMessageBox.critical(self, "वर्ग अयशस्वी", f"रक्कम वर्ग करता आली नाही:\n{err_msg}")

    def _on_fingerprint_no_match(self):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self.fp_anim_icon.setText("❌")
        self.scan_prompt_mr.setText("फिंगरप्रिंट नोंदणीकृत नाही.")
        self.scan_prompt_mr.setStyleSheet("color: #DC2626; font-size: 18px; font-weight: 800;")
        self.scan_status_live.setText("या फिंगरप्रिंटसाठी कोणतीही नोंद आढळली नाही. कृपया पुन्हा प्रयत्न करा.")
        try:
            self._voice.not_recognized()
        except Exception:
            pass
        QMessageBox.warning(
            self,
            "फिंगरप्रिंट नोंदणीकृत नाही",
            "या फिंगरप्रिंटची प्रणालीत नोंद आढळली नाही.\n"
            "कृपया ज्या सभासदाचे खाते आहे त्यांचाच नोंदणीकृत बोटाचा ठसा ठेवा."
        )

    def _on_fingerprint_low_confidence(self, fid: int, conf: int):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self.fp_anim_icon.setText("⚠️")
        self.scan_status_live.setText(f"बायोमेट्रिक ठसा गुणवत्ता अपुरी ({conf}%). कृपया बोट मध्यभागी घट्ट ठेवा.")
        try:
            self._voice.low_confidence()
        except Exception:
            pass

    def _on_fingerprint_scan_error(self, err_msg: str):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self.fp_anim_icon.setText("🔌")
        self.scan_status_live.setText(f"स्कॅनर त्रुटी: {err_msg}")
        try:
            self._voice.sensor_error()
        except Exception:
            pass

    def _abort_scan_to_form(self):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker.wait()
        self.stack.setCurrentIndex(0)

    # ═════════════════════════════════════════════════════════════════════════
    # Success View, PDF Invoice Generation & WhatsApp Dispatch
    # ═════════════════════════════════════════════════════════════════════════
    def _on_transfer_success(self, result: dict):
        amt = float(result.get("amount", self.amount_spin.value()))
        sav_after = float(result.get("savings_balance_after", 0.0))
        wal_after = float(result.get("wallet_balance_after", 0.0))
        sav_before = sav_after + amt
        wal_before = max(0.0, wal_after - amt)
        ref_no = result.get("reference_number", f"JGB-TRF-{int(time.time())}")

        name = self.member_summary.get("full_name", "सभासद")
        mem_id = self.member_summary.get("member_id", "MBR-0001")
        sav_acc = self.member_summary.get("account_number", "SB-000000")
        wal_id = self.member_summary.get("wallet_id", "WAL-0001")
        mob = self.member_summary.get("mobile", "")
        now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")

        # Populate Success Card
        self.suc_amt_lbl.setText(f"₹ {amt:,.2f}")
        self.suc_name.setText(name)
        self.suc_mem_id.setText(mem_id)
        self.suc_sav_acc.setText(sav_acc)
        self.suc_wal_id.setText(wal_id)
        self.suc_txn_id.setText(ref_no)
        self.suc_sav_bal.setText(f"₹{sav_before:,.2f}  ➔  ₹{sav_after:,.2f}")
        self.suc_wal_bal.setText(f"₹{wal_before:,.2f}  ➔  ₹{wal_after:,.2f}")
        self.suc_datetime.setText(now_str)

        # Generate Official PDF Receipt
        try:
            self._generated_pdf_path = generate_transfer_receipt(
                txn_id             = ref_no,
                customer_name      = name,
                member_id          = mem_id,
                savings_account_no = sav_acc,
                wallet_id          = wal_id,
                amount             = amt,
                savings_before     = sav_before,
                savings_after      = sav_after,
                wallet_before      = wal_before,
                wallet_after       = wal_after,
                registered_mobile  = mob,
            )
        except Exception as pdf_err:
            print(f"[Transfer Receipt] PDF Notice: {pdf_err}")

        # Auto-send WhatsApp receipt silently if mobile exists
        if mob:
            try:
                send_transfer_whatsapp_receipt(
                    customer_id           = self.member_summary.get("id"),
                    customer_mobile       = mob,
                    customer_name         = name,
                    member_id             = mem_id,
                    savings_account_no    = sav_acc,
                    wallet_id             = wal_id,
                    amount                = amt,
                    savings_balance_after = sav_after,
                    wallet_balance_after  = wal_after,
                    transaction_id        = ref_no,
                    open_browser          = False,
                )
            except Exception as wa_err:
                print(f"[WhatsApp Transfer] Notice: {wa_err}")

        # Play Success Marathi Voice
        try:
            self._voice.payment_success()
        except Exception:
            pass

        # Refresh member summary with updated balances
        if self.member_summary:
            cid = str(self.member_summary.get("id") or self.member_summary.get("mobile", ""))
            updated = wallet_svc.get_member_banking_summary(cid)
            if updated:
                self.member_summary = updated
                self.sav_bal_val.setText(f"₹{updated.get('savings_balance', 0.0):,.2f}")
                self.sav_sub_val.setText(f"उपलब्ध: ₹{updated.get('savings_balance', 0.0):,.2f} · SAVINGS")
                self.wal_bal_val.setText(f"₹{updated.get('wallet_balance', 0.0):,.2f}")
                self._update_preview_card()

        # Switch to Success Page
        self.stack.setCurrentIndex(2)
        self.transfer_completed.emit(result)

    def _on_external_balance_update(self, user_id=None, details=None):
        """Update live member balances if updated externally while dialog is open."""
        if not self.member_summary:
            return
        cid = str(self.member_summary.get("id") or self.member_summary.get("mobile", ""))
        updated = wallet_svc.get_member_banking_summary(cid)
        if updated:
            self.member_summary = updated
            self.sav_bal_val.setText(f"₹{updated.get('savings_balance', 0.0):,.2f}")
            self.sav_sub_val.setText(f"उपलब्ध: ₹{updated.get('savings_balance', 0.0):,.2f} · SAVINGS")
            self.wal_bal_val.setText(f"₹{updated.get('wallet_balance', 0.0):,.2f}")
            self._update_preview_card()

    def _open_pdf_receipt(self):
        if not self._generated_pdf_path or not os.path.exists(self._generated_pdf_path):
            QMessageBox.information(self, "पावती", "PDF पावती उपलब्ध नाही.")
            return
        try:
            if platform.system() == "Windows":
                os.startfile(self._generated_pdf_path)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", self._generated_pdf_path])
            else:
                subprocess.Popen(["xdg-open", self._generated_pdf_path])
        except Exception as exc:
            QMessageBox.warning(self, "त्रुटी", f"पावती उघडता आली नाही: {exc}")

    def _dispatch_whatsapp_receipt(self):
        if not self.member_summary:
            return
        mob = self.member_summary.get("mobile", "")
        if not mob:
            QMessageBox.warning(self, "मोबाईल आवश्यक", "या सभासदाचा नोंदणीकृत मोबाईल क्रमांक आढळला नाही.")
            return

        res = send_transfer_whatsapp_receipt(
            customer_id           = self.member_summary.get("id"),
            customer_mobile       = mob,
            customer_name         = self.member_summary.get("full_name"),
            member_id             = self.member_summary.get("member_id"),
            savings_account_no    = self.member_summary.get("account_number"),
            wallet_id             = self.member_summary.get("wallet_id"),
            amount                = float(self._transfer_result.get("amount", self.amount_spin.value())) if self._transfer_result else self.amount_spin.value(),
            savings_balance_after = float(self._transfer_result.get("savings_balance_after", 0.0)) if self._transfer_result else 0.0,
            wallet_balance_after  = float(self._transfer_result.get("wallet_balance_after", 0.0)) if self._transfer_result else 0.0,
            transaction_id        = self._transfer_result.get("reference_number", "") if self._transfer_result else "",
            open_browser          = True,
        )
        if res.get("success"):
            QMessageBox.information(
                self, "WhatsApp पावती",
                f"✅ WhatsApp पावती नोंदणीकृत क्रमांकावर (+91 {mob}) पाठवली आहे!"
            )
        else:
            QMessageBox.warning(self, "त्रुटी", f"WhatsApp पाठवता आले नाही: {res.get('detail')}")

    def closeEvent(self, event):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker.wait()
        super().closeEvent(event)
