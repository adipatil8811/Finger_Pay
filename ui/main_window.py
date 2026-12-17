"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Main Window Shell with Institutional Header, Compliance Strip,
and Role-based Navigation.
"""

import os
import sys
from datetime import datetime

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QSizePolicy
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ui.billing_screen import BillingScreen
from ui.transactions_screen import TransactionsScreen
from ui.janhit_wallet_screen import JanhitWalletScreen
from ui.admin_panel import AdminPanel


class MainWindow(QMainWindow):
    def __init__(self, user: dict):
        super().__init__()
        self.user = user
        self.setWindowTitle("जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा – डिजिटल बँकिंग प्रणाली")
        self.setMinimumSize(1200, 750)
        self._build_ui()
        self._start_clock()

    def _build_ui(self):
        from assets.styles import STYLESHEET
        self.setStyleSheet(STYLESHEET)

        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)

        root_vbox = QVBoxLayout(central)
        root_vbox.setContentsMargins(0, 0, 0, 0)
        root_vbox.setSpacing(0)

        # ── 1. Top Full-Width Institutional Header (78px normalized) ──────────
        inst_header = QWidget()
        inst_header.setObjectName("institutionalHeader")
        inst_header.setFixedHeight(78)
        ih_layout = QHBoxLayout(inst_header)
        ih_layout.setContentsMargins(20, 6, 20, 6)
        ih_layout.setSpacing(14)

        # Left Emblem
        emblem_lbl = QLabel("🏛️")
        emblem_lbl.setAlignment(Qt.AlignCenter)
        emblem_lbl.setStyleSheet("""
            font-size: 26px;
            background: rgba(255, 255, 255, 0.15);
            border: 1.5px solid #D4AF37;
            border-radius: 22px;
            min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px;
        """)
        ih_layout.addWidget(emblem_lbl)

        # Title Block
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_box.setAlignment(Qt.AlignVCenter)

        org_mr = QLabel("जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा")
        org_mr.setObjectName("orgNameMarathi")

        org_en = QLabel("Janhit Rural Non-Agricultural Co-op Credit Society Ltd., Yermala")
        org_en.setObjectName("orgNameEnglish")

        motto_row = QHBoxLayout()
        motto_row.setSpacing(8)
        motto_row.setContentsMargins(0, 1, 0, 0)
        motto_lbl = QLabel("॥ सहकार • स्वाभिमान • स्वावलंबन ॥")
        motto_lbl.setObjectName("orgMotto")
        motto_row.addWidget(motto_lbl)
        motto_row.addStretch()

        title_box.addWidget(org_mr)
        title_box.addWidget(org_en)
        title_box.addLayout(motto_row)
        ih_layout.addLayout(title_box)

        ih_layout.addStretch()

        # Right Contact & Branch Info
        contact_box = QVBoxLayout()
        contact_box.setSpacing(1)
        contact_box.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        branch_lbl = QLabel("📍 मुख्य शाखा: येरमाळा, ता. कळंब, जि. धाराशिव")
        branch_lbl.setObjectName("orgContactInfo")
        branch_lbl.setAlignment(Qt.AlignRight)

        contact_lbl = QLabel("✉️ janhitpatsanstha@gmail.com  |  📞 +91 9209601901")
        contact_lbl.setObjectName("orgContactInfo")
        contact_lbl.setAlignment(Qt.AlignRight)

        contact_box.addWidget(branch_lbl)
        contact_box.addWidget(contact_lbl)
        ih_layout.addLayout(contact_box)

        root_vbox.addWidget(inst_header)

        # ── 2. Compliance & Registration Blue Strip (26px normalized) ─────────
        comp_strip = QWidget()
        comp_strip.setObjectName("complianceStrip")
        comp_strip.setFixedHeight(26)
        cs_layout = QHBoxLayout(comp_strip)
        cs_layout.setContentsMargins(20, 0, 20, 0)

        reg_text = QLabel(
            "📋 नोंदणी क्र. OMD/KLB/RBN/1024  •  PAN: AAATJ1234F  •  GSTIN: 27AAATJ1234F1ZV  •  "
            "🛡️ ISO 9001:2015 प्रमाणित पतसंस्था  •  दैनिक बायोमेट्रिक बँकिंग प्रणाली"
        )
        reg_text.setObjectName("complianceText")
        cs_layout.addWidget(reg_text)
        cs_layout.addStretch()

        status_text = QLabel("● प्रणाली सक्रिय / System Online")
        status_text.setStyleSheet("color: #4ADE80; font-weight: 700; font-size: 11px;")
        cs_layout.addWidget(status_text)

        root_vbox.addWidget(comp_strip)

        # ── 3. Main Body (Sidebar + Content) ──────────────────────────────────
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Sidebar (Normalized 240px width) ───────────────────────────────────
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(240)
        sv = QVBoxLayout(sidebar)
        sv.setContentsMargins(10, 14, 10, 14)
        sv.setSpacing(4)

        menu_hdr = QLabel("📋 मुख्य मेनू / MAIN MENU")
        menu_hdr.setObjectName("sidebarHeader")
        sv.addWidget(menu_hdr)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background: #E2D8C0; margin: 4px 6px 8px 6px;")
        sep.setFixedHeight(1)
        sv.addWidget(sep)

        is_admin = self.user.get("role") == "admin"

        # Build bilingual nav items
        nav_items = [
            ("🛒", "बिलिंग व पेमेंट", "Billing & POS", 0),
            ("📜", "पासबुक व व्यवहार", "Transactions", 1),
            ("🏛️", "जनहित बँक वॉलेट", "Janhit Wallet", 2),
        ]
        if is_admin:
            nav_items.append(("⚙️", "संस्था प्रशासन", "Admin Panel", 3))

        self._nav_btns = []
        self._nav_map = {}

        for i, (icon, mr_label, en_label, stack_idx) in enumerate(nav_items):
            btn = QPushButton(f" {icon}  {mr_label}\n     {en_label}")
            btn.setObjectName("sidebarBtn")
            btn.setCheckable(True)
            btn.setFixedHeight(46)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, si=stack_idx: self._navigate(si))
            sv.addWidget(btn)
            self._nav_btns.append(btn)
            self._nav_map[i] = stack_idx

        sv.addStretch()

        # Society trust seal in sidebar
        trust_card = QFrame()
        trust_card.setStyleSheet("""
            background: #FAF6EB;
            border: 1px solid #D5C9AC;
            border-radius: 8px;
            padding: 8px;
        """)
        tc_layout = QVBoxLayout(trust_card)
        tc_layout.setSpacing(4)
        tc_layout.setContentsMargins(8, 8, 8, 8)
        t_icon = QLabel("🌾 सहकारातून समृद्धी")
        t_icon.setStyleSheet("color: #7B1E1E; font-weight: 800; font-size: 11px;")
        t_icon.setAlignment(Qt.AlignCenter)
        t_sub = QLabel("100% सुरक्षित बायोमेट्रिक प्रणाली")
        t_sub.setStyleSheet("color: #64748B; font-size: 10px;")
        t_sub.setAlignment(Qt.AlignCenter)
        tc_layout.addWidget(t_icon)
        tc_layout.addWidget(t_sub)
        sv.addWidget(trust_card)
        sv.addSpacing(10)

        # Role badge
        role = self.user.get("role", "")
        role_title = "संस्था व्यवस्थापक (ADMIN)" if is_admin else "रोकडपाल / कॅशियर (CASHIER)"
        role_badge = QLabel(role_title)
        role_badge.setObjectName("badgeAdmin" if is_admin else "badgeCashier")
        role_badge.setAlignment(Qt.AlignCenter)
        sv.addWidget(role_badge, alignment=Qt.AlignLeft)

        user_lbl = QLabel(f"👤  {self.user.get('username', '')}")
        user_lbl.setStyleSheet("color: #1F3A5F; font-size: 12px; font-weight: 700; padding: 4px 6px;")
        sv.addWidget(user_lbl)

        logout_btn = QPushButton("⏻  लॉग आउट / Logout")
        logout_btn.setObjectName("sidebarBtn")
        logout_btn.setStyleSheet("""
            QPushButton#sidebarBtn {
                color: #DC2626;
                font-weight: 700;
            }
            QPushButton#sidebarBtn:hover {
                background-color: #FEE2E2;
                color: #B91C1C;
            }
        """)
        logout_btn.setCursor(Qt.PointingHandCursor)
        logout_btn.clicked.connect(self._logout)
        sv.addWidget(logout_btn)

        # ── Content area ──────────────────────────────────────────────────────
        content_area = QWidget()
        content_area.setObjectName("centralWidget")
        ca_layout = QVBoxLayout(content_area)
        ca_layout.setContentsMargins(0, 0, 0, 0)
        ca_layout.setSpacing(0)

        # Page Sub-Header (Normalized 48px height)
        header = QWidget()
        header.setObjectName("header")
        header.setFixedHeight(48)
        hh = QHBoxLayout(header)
        hh.setContentsMargins(20, 0, 20, 0)

        self.page_title_lbl = QLabel("बिलिंग व पेमेंट काउंटर / Billing & Counter POS")
        self.page_title_lbl.setObjectName("headerTitle")
        hh.addWidget(self.page_title_lbl)
        hh.addStretch()

        self.clock_lbl = QLabel()
        self.clock_lbl.setObjectName("headerInfo")
        hh.addWidget(self.clock_lbl)
        ca_layout.addWidget(header)

        # Stacked pages
        self.stack = QStackedWidget()
        self.billing_screen = BillingScreen(self.user)
        self.transactions_screen = TransactionsScreen()
        self.janhit_wallet_screen = JanhitWalletScreen(self.user)
        self.admin_panel = AdminPanel(self.user)

        self.stack.addWidget(self.billing_screen)       # index 0
        self.stack.addWidget(self.transactions_screen)  # index 1
        self.stack.addWidget(self.janhit_wallet_screen) # index 2
        self.stack.addWidget(self.admin_panel)          # index 3
        ca_layout.addWidget(self.stack, 1)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(content_area, 1)

        root_vbox.addLayout(main_layout, 1)

        self.statusBar().setFixedHeight(28)
        self.statusBar().showMessage(
            f"  जनहित ग्रामीण पतसंस्था येरमाळा  ·  कर्मचारी: {self.user.get('username', '')}  ·  "
            f"भूमिका: {role.upper()}  ·  ISO 9001:2015 प्रमाणित प्रणाली"
        )

        from modules.balance_bus import balance_bus
        balance_bus.global_refresh_requested.connect(self._on_global_refresh)

        self._navigate(0)

    def _on_global_refresh(self):
        """Dispatches refresh to whichever screen is currently active or open."""
        curr_idx = self.stack.currentIndex()
        if curr_idx == 1:
            self.transactions_screen._load_transactions()
        elif curr_idx == 2:
            self.janhit_wallet_screen.refresh_balances()
        elif curr_idx == 3:
            self.admin_panel._load_customers()

    def _navigate(self, stack_index: int):
        titles = {
            0: "बिलिंग व पेमेंट काउंटर / Billing & Member Counter POS",
            1: "सदस्य पासबुक व व्यवहार नोंदी / Member Passbook & Transaction Ledger",
            2: "जनहित बँक खात्यातून वॉलेट व्यवस्थापन / Janhit Internal Wallet Dashboard",
            3: "संस्था प्रशासन व सभासद व्यवस्थापन / Administration & Member Management"
        }
        self.stack.setCurrentIndex(stack_index)
        self.page_title_lbl.setText(titles.get(stack_index, ""))

        for i, btn in enumerate(self._nav_btns):
            btn.setChecked(self._nav_map.get(i) == stack_index)

        # Serial port management
        if stack_index == 0:
            self.billing_screen.resume_serial()
        else:
            self.billing_screen.suspend_serial()

        if stack_index == 1:
            self.transactions_screen._load_transactions()
        elif stack_index == 2:
            self.janhit_wallet_screen._refresh_ledgers()

    def _start_clock(self):
        self._update_clock()
        timer = QTimer(self)
        timer.timeout.connect(self._update_clock)
        timer.start(1000)

    def _update_clock(self):
        now = datetime.now().strftime("%A, %d %b %Y   %I:%M:%S %p")
        self.clock_lbl.setText(f"🕒 {now}")

    def _logout(self):
        self.billing_screen.suspend_serial()
        self.close()
        import subprocess
        subprocess.Popen([sys.executable, "finger-pay-main/main.py"])
