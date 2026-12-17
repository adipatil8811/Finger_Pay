"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Maryadit, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Janhit Internal Bank Account & Member Wallet Management Dashboard
(जनहित बँक वॉलेट व सदस्य निधी व्यवस्थापन स्क्रीन)
"""

import os
import sys
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QTableWidget, QTableWidgetItem,
    QHeaderView, QTabWidget, QMessageBox, QAbstractItemView,
    QSizePolicy
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont

import modules.wallet_service as wallet_svc
from modules.balance_bus import balance_bus
from ui.janhit_transfer_dialog import JanhitTransferDialog


class JanhitWalletScreen(QWidget):
    """Production-grade Janhit Internal Banking & Biometric Wallet Management Screen."""

    def __init__(self, user: dict = None):
        super().__init__()
        self.user = user or {"username": "admin", "role": "admin"}
        self.active_member = None
        self._build_ui()
        self._load_default_member()

        # Connect to real-time global balance updates
        balance_bus.balance_updated.connect(self._on_balance_updated)
        balance_bus.transaction_recorded.connect(lambda _: self.refresh_balances())
        balance_bus.global_refresh_requested.connect(self.refresh_balances)

    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(14)

        # ── 1. Top Section: Institutional Search & Quick Member Filter ────────
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        search_box = QFrame()
        search_box.setStyleSheet("background: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 8px;")
        search_box.setFixedHeight(42)
        sb_lay = QHBoxLayout(search_box)
        sb_lay.setContentsMargins(12, 0, 8, 0)
        sb_lay.setSpacing(8)

        search_ic = QLabel("🔍")
        search_ic.setStyleSheet("font-size: 15px;")
        sb_lay.addWidget(search_ic)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("सभासद शोधा – १० अंकी मोबाईल किंवा खाते क्र. (उदा. 9209601901)")
        self.search_input.setStyleSheet("border: none; font-size: 13px; color: #1F3A5F; font-weight: 600; background: transparent;")
        self.search_input.returnPressed.connect(self._search_member)
        sb_lay.addWidget(self.search_input, 1)

        search_btn = QPushButton("शोधा / Search")
        search_btn.setObjectName("secondaryBtn")
        search_btn.setFixedHeight(32)
        search_btn.setCursor(Qt.PointingHandCursor)
        search_btn.clicked.connect(self._search_member)
        sb_lay.addWidget(search_btn)
        top_row.addWidget(search_box, 1)

        # Direct Transfer Action Button
        self.quick_trf_btn = QPushButton("📥जनहित खात्यातून वॉलेटमध्ये भरा / Transfer Money")
        self.quick_trf_btn.setObjectName("primaryBtn")
        self.quick_trf_btn.setFixedHeight(42)
        self.quick_trf_btn.setCursor(Qt.PointingHandCursor)
        self.quick_trf_btn.clicked.connect(self._open_transfer_dialog)
        top_row.addWidget(self.quick_trf_btn)

        v.addLayout(top_row)

        # ── 2. Member Profile & Dual Balances Institutional Hero Card ────────
        self.hero_card = QFrame()
        self.hero_card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFFDF9, stop:0.6 #FAF5E8, stop:1 #F5EFE0);
                border: 1.5px solid #D4AF37;
                border-radius: 12px;
            }
        """)
        hc_lay = QVBoxLayout(self.hero_card)
        hc_lay.setContentsMargins(18, 14, 18, 14)
        hc_lay.setSpacing(12)

        # Member Info Bar
        info_bar = QHBoxLayout()
        self.name_lbl = QLabel("👤 सभासद: आदित्य (Aditya)")
        self.name_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #1F3A5F;")
        self.mbr_id_badge = QLabel("MBR-0021")
        self.mbr_id_badge.setStyleSheet("background: #1F3A5F; color: #FFFFFF; font-weight: 700; font-size: 11px; padding: 3px 10px; border-radius: 6px;")
        self.branch_lbl = QLabel("📍 शाखा: येरमाळा")
        self.branch_lbl.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 600;")
        self.kyc_badge = QLabel("🛡️ प्रमाणित बायोमेट्रिक / KYC Active")
        self.kyc_badge.setStyleSheet("color: #047857; font-weight: 700; font-size: 12px;")

        info_bar.addWidget(self.name_lbl)
        info_bar.addWidget(self.mbr_id_badge)
        info_bar.addSpacing(10)
        info_bar.addWidget(self.branch_lbl)
        info_bar.addStretch()
        info_bar.addWidget(self.kyc_badge)
        hc_lay.addLayout(info_bar)

        # Balances & Quick Operations Row
        hero_grid = QHBoxLayout()
        hero_grid.setSpacing(12)

        # Box 1: Janhit Savings Account
        sav_box = QFrame()
        sav_box.setStyleSheet("background: #EFF6FF; border: 1.5px solid #93C5FD; border-radius: 10px;")
        sb_inner = QVBoxLayout(sav_box)
        sb_inner.setContentsMargins(14, 12, 14, 12)
        sb_inner.setSpacing(2)
        sb_t = QLabel("💳 जनहित बचत खाते शिल्लक")
        sb_t.setStyleSheet("color: #1E40AF; font-weight: 700; font-size: 12px;")
        self.acc_number_lbl = QLabel("खाते क्र.: JGB-SAV-102401")
        self.acc_number_lbl.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 600;")
        self.savings_val_lbl = QLabel("₹ 25,000.00")
        self.savings_val_lbl.setStyleSheet("color: #1E40AF; font-size: 24px; font-weight: 900; margin-top: 4px;")
        sb_inner.addWidget(sb_t)
        sb_inner.addWidget(self.acc_number_lbl)
        sb_inner.addWidget(self.savings_val_lbl)
        hero_grid.addWidget(sav_box, 1)

        # Box 2: FingerPay Wallet
        wal_box = QFrame()
        wal_box.setStyleSheet("background: #ECFDF5; border: 1.5px solid #6EE7B7; border-radius: 10px;")
        wb_inner = QVBoxLayout(wal_box)
        wb_inner.setContentsMargins(14, 12, 14, 12)
        wb_inner.setSpacing(2)
        wb_t = QLabel("🫆 जनहित फिंगरपे वॉलेट शिल्लक")
        wb_t.setStyleSheet("color: #065F46; font-weight: 700; font-size: 12px;")
        self.wallet_id_lbl = QLabel("वॉलेट क्र.: WAL-0001 (झटपट पेमेंट)")
        self.wallet_id_lbl.setStyleSheet("color: #047857; font-size: 11px; font-weight: 600;")
        self.wallet_val_lbl = QLabel("₹ 2,000.00")
        self.wallet_val_lbl.setStyleSheet("color: #047857; font-size: 24px; font-weight: 900; margin-top: 4px;")
        wb_inner.addWidget(wb_t)
        wb_inner.addWidget(self.wallet_id_lbl)
        wb_inner.addWidget(self.wallet_val_lbl)
        hero_grid.addWidget(wal_box, 1)

        # Box 3: Quick Action Buttons inside hero card
        act_box = QFrame()
        act_box.setStyleSheet("background: #FFFFFF; border: 1.5px solid #E2D8C0; border-radius: 10px;")
        act_box.setMinimumWidth(280)
        ab_inner = QVBoxLayout(act_box)
        ab_inner.setContentsMargins(12, 10, 12, 10)
        ab_inner.setSpacing(12)

        action_btn_style = """
            QPushButton {
                background-color: #FFFFFF;
                color: #1F3A5F;
                border: 1.5px solid #CBD5E1;
                border-radius: 8px;
                padding: 10px 14px 10px 14px;
                font-family: 'Poppins', 'Mukta', 'Noto Sans Devanagari', sans-serif;
                font-size: 13px;
                font-weight: 600;
                text-align: left;
                min-height: 58px;
            }
            QPushButton:hover {
                background-color: #F8FAFC;
                border-color: #1F3A5F;
                color: #1F3A5F;
            }
            QPushButton:pressed {
                background-color: #E2E8F0;
            }
        """

        trf_btn = QPushButton("📥  जनहित बचत खात्यातून वॉलेटमध्ये भरा\n      Transfer from Savings to Wallet")
        trf_btn.setStyleSheet(action_btn_style)
        trf_btn.setMinimumHeight(58)
        trf_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        trf_btn.setCursor(Qt.PointingHandCursor)
        trf_btn.clicked.connect(self._open_transfer_dialog)

        wdr_btn = QPushButton("📤  वॉलेटमधून बचत खात्यात वर्ग\n      Transfer from Wallet to Savings")
        wdr_btn.setStyleSheet(action_btn_style)
        wdr_btn.setMinimumHeight(58)
        wdr_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        wdr_btn.setCursor(Qt.PointingHandCursor)
        wdr_btn.clicked.connect(self._withdraw_to_savings)

        ab_inner.addWidget(trf_btn, 1)
        ab_inner.addWidget(wdr_btn, 1)
        hero_grid.addWidget(act_box, 1)

        hc_lay.addLayout(hero_grid)
        v.addWidget(self.hero_card)

        # ── 3. Multi-Tab Transaction Passbook Ledger ─────────────────────────
        tabs = QTabWidget()
        tabs.addTab(self._build_wallet_ledger_tab(), "🫆 फिंगरपे वॉलेट पासबुक / Wallet Ledger")
        tabs.addTab(self._build_savings_ledger_tab(), "💳 जनहित बचत खाते पासबुक / Savings Passbook")
        tabs.addTab(self._build_merchant_ledger_tab(), "🛒 बायोमेट्रिक मर्चंट पेमेंट्स / POS Transactions")
        v.addWidget(tabs, 1)

    # ── Tab 1: Wallet Ledger ──────────────────────────────────────────────────
    def _build_wallet_ledger_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)

        self.wallet_table = QTableWidget(0, 6)
        self.wallet_table.setHorizontalHeaderLabels([
            "व्यवहार क्र. (Txn ID)", "दिनांक व वेळ (Date)", "प्रकार (Type)",
            "स्रोत (Source)", "रक्कम (Amount)", "शिल्लक (Balance After)"
        ])
        self.wallet_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.wallet_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.wallet_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.wallet_table.verticalHeader().setVisible(False)
        self.wallet_table.setAlternatingRowColors(True)
        lay.addWidget(self.wallet_table)
        return w

    # ── Tab 2: Savings Passbook ───────────────────────────────────────────────
    def _build_savings_ledger_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)

        self.savings_table = QTableWidget(0, 6)
        self.savings_table.setHorizontalHeaderLabels([
            "नोंद क्र. (ID)", "दिनांक व वेळ (Date)", "खाते क्र. (Account No)",
            "तपशील (Narration)", "प्रकार (Type)", "रक्कम (Amount)"
        ])
        self.savings_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.savings_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.savings_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.savings_table.verticalHeader().setVisible(False)
        self.savings_table.setAlternatingRowColors(True)
        lay.addWidget(self.savings_table)
        return w

    # ── Tab 3: Merchant POS Transactions ─────────────────────────────────────
    def _build_merchant_ledger_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)

        self.merchant_table = QTableWidget(0, 6)
        self.merchant_table.setHorizontalHeaderLabels([
            "पावती क्र. (Invoice No)", "दिनांक (Date)", "सभासद (Member)",
            "बायोमेट्रिक स्थिती (Biometric)", "रक्कम (Amount)", "स्थिती (Status)"
        ])
        self.merchant_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.merchant_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.merchant_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.merchant_table.verticalHeader().setVisible(False)
        self.merchant_table.setAlternatingRowColors(True)
        lay.addWidget(self.merchant_table)
        return w

    # ── Data Loading & Member Selection ───────────────────────────────────────
    def _load_default_member(self):
        # Look for primary member (Aditya or first registered member)
        summary = wallet_svc.get_member_banking_summary("9209601901") or wallet_svc.get_member_banking_summary("1")
        if summary:
            self._display_member(summary)
        self._refresh_ledgers()

    def _search_member(self):
        q = self.search_input.text().strip()
        if not q:
            QMessageBox.warning(self, "मोबाईल आवश्यक", "कृपया १० अंकी मोबाईल किंवा खाते नंबर प्रविष्ट करा.")
            return
        summary = wallet_svc.get_member_banking_summary(q)
        if not summary:
            QMessageBox.warning(self, "आढळले नाही", f"'{q}' साठी सभासद नोंद आढळली नाही.")
            return
        self._display_member(summary)
        self._refresh_ledgers()

    def _display_member(self, summary: dict):
        self.active_member = summary
        self.name_lbl.setText(f"👤 सभासद: {summary['full_name']}")
        self.mbr_id_badge.setText(summary["member_id"])
        self.branch_lbl.setText(f"📍 शाखा: {summary['branch']}")
        self.acc_number_lbl.setText(f"खाते क्र.: {summary['account_number']}")
        self.wallet_id_lbl.setText(f"वॉलेट क्र.: {summary['wallet_id']} (झटपट पेमेंट)")
        self.savings_val_lbl.setText(f"₹ {summary['savings_balance']:,.2f}")
    def _clear_member_display(self):
        self.active_member = None
        self.name_lbl.setText("👤 सभासद: कोणताही सभासद निवडलेला नाही (No Member Selected)")
        self.mbr_id_badge.setText("MBR-0000")
        self.branch_lbl.setText("📍 शाखा: मुख्य शाखा येरमाळा")
        self.acc_number_lbl.setText("खाते क्र.: —")
        self.wallet_id_lbl.setText("वॉलेट क्र.: —")
        self.savings_val_lbl.setText("₹ 0.00")
        self.wallet_val_lbl.setText("₹ 0.00")

    def refresh_balances(self):
        """Immediately refresh active member profile balances and all 3 passbook ledgers."""
        if self.active_member:
            cid = str(self.active_member.get("id") or self.active_member.get("mobile", ""))
            updated = wallet_svc.get_member_banking_summary(cid)
            if updated:
                self._display_member(updated)
            else:
                self._clear_member_display()
        else:
            self._load_default_member()
        self._refresh_ledgers()


    def _on_balance_updated(self, user_id=None, details=None):
        self.refresh_balances()

    def _refresh_ledgers(self):
        cid = self.active_member.get("id", 1) if self.active_member else None
        acc_no = self.active_member.get("account_number") if self.active_member else None

        # 1. Wallet Ledger
        w_txns = wallet_svc.get_transaction_history(cid)
        self.wallet_table.setRowCount(0)
        for t in reversed(w_txns):
            row = self.wallet_table.rowCount()
            self.wallet_table.insertRow(row)
            self.wallet_table.setItem(row, 0, QTableWidgetItem(t.get("reference_number", "")))
            self.wallet_table.setItem(row, 1, QTableWidgetItem(str(t.get("created_at", ""))))
            
            type_item = QTableWidgetItem(t.get("type", "CREDIT"))
            type_item.setForeground(QColor("#047857") if t.get("type") == "CREDIT" else QColor("#DC2626"))
            self.wallet_table.setItem(row, 2, type_item)
            
            self.wallet_table.setItem(row, 3, QTableWidgetItem(t.get("source", "")))
            self.wallet_table.setItem(row, 4, QTableWidgetItem(f"₹{float(t.get('amount', 0)):,.2f}"))
            self.wallet_table.setItem(row, 5, QTableWidgetItem(f"₹{float(t.get('balance_after', 0)):,.2f}"))

        # 2. Savings Ledger
        s_txns = wallet_svc.get_savings_account_transactions(acc_no)
        self.savings_table.setRowCount(0)
        for t in reversed(s_txns):
            row = self.savings_table.rowCount()
            self.savings_table.insertRow(row)
            self.savings_table.setItem(row, 0, QTableWidgetItem(f"ACC-TXN-{t.get('transaction_id', row+1):04d}"))
            self.savings_table.setItem(row, 1, QTableWidgetItem(str(t.get("created_at", ""))))
            self.savings_table.setItem(row, 2, QTableWidgetItem(str(t.get("account_number", ""))))
            self.savings_table.setItem(row, 3, QTableWidgetItem(str(t.get("narration", ""))))
            
            type_item = QTableWidgetItem(t.get("type", "DEBIT"))
            type_item.setForeground(QColor("#DC2626") if t.get("type") == "DEBIT" else QColor("#047857"))
            self.savings_table.setItem(row, 4, type_item)
            
            self.savings_table.setItem(row, 5, QTableWidgetItem(f"₹{float(t.get('amount', 0)):,.2f}"))

        # 3. Merchant Transactions
        m_txns = wallet_svc.get_merchant_transactions()
        self.merchant_table.setRowCount(0)
        for t in reversed(m_txns):
            row = self.merchant_table.rowCount()
            self.merchant_table.insertRow(row)
            self.merchant_table.setItem(row, 0, QTableWidgetItem(t.get("invoice_number", "")))
            self.merchant_table.setItem(row, 1, QTableWidgetItem(str(t.get("created_at", ""))))
            self.merchant_table.setItem(row, 2, QTableWidgetItem(self.active_member.get("full_name", "सभासद") if self.active_member else "सभासद"))
            self.merchant_table.setItem(row, 3, QTableWidgetItem("✅ Verified" if t.get("fingerprint_verified") else "Manual"))
            self.merchant_table.setItem(row, 4, QTableWidgetItem(f"₹{float(t.get('amount', 0)):,.2f}"))
            self.merchant_table.setItem(row, 5, QTableWidgetItem("यशस्वी / SUCCESS"))

    def _open_transfer_dialog(self):
        prefill = self.active_member.get("mobile", "") if self.active_member else ""
        dlg = JanhitTransferDialog(prefill_mobile=prefill, parent=self)
        if dlg.exec_() == JanhitTransferDialog.Accepted:
            if self.active_member:
                updated = wallet_svc.get_member_banking_summary(str(self.active_member["id"]))
                if updated:
                    self._display_member(updated)
            self._refresh_ledgers()

    def _withdraw_to_savings(self):
        if not self.active_member:
            return
        wal_bal = self.active_member.get("wallet_balance", 0.0)
        if wal_bal <= 0:
            QMessageBox.warning(self, "अपुरी शिल्लक", "वॉलेटमध्ये पुरेशी शिल्लक नाही.")
            return

        res = QMessageBox.question(
            self, "बचत खात्यात वर्ग करा",
            f"वॉलेटमधील सर्व शिल्लक ₹{wal_bal:,.2f} जनहित बचत खात्यात परत वर्ग करायची आहे का?",
            QMessageBox.Yes | QMessageBox.No
        )
        if res == QMessageBox.Yes:
            w_res = wallet_svc.withdraw_to_janhit_account(self.active_member["id"], wal_bal)
            if w_res.get("success"):
                QMessageBox.information(
                    self, "यशस्वी",
                    f"✅ ₹{wal_bal:,.2f} रक्कम जनहित बचत खात्यात परत जमा झाली!"
                )
                updated = wallet_svc.get_member_banking_summary(str(self.active_member["id"]))
                if updated:
                    self._display_member(updated)
                self._refresh_ledgers()
            else:
                QMessageBox.critical(self, "त्रुटी", "वर्ग करता आले नाही.")
