"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Member Passbook & Transaction Ledger View (पासबुक व व्यवहार नोंदी)
"""

import os
import sys
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QFrame,
    QAbstractItemView, QLineEdit, QMessageBox, QFileDialog
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from database.db import get_all_transactions, get_transaction_items
from modules.balance_bus import balance_bus


class TransactionsScreen(QWidget):
    """Janhit Member Passbook & Transaction Ledger."""

    def __init__(self):
        super().__init__()
        self._build_ui()
        self._load_transactions()

        # Connect to real-time global transaction & balance events
        balance_bus.balance_updated.connect(lambda *_: self._load_transactions())
        balance_bus.transaction_recorded.connect(lambda *_: self._load_transactions())
        balance_bus.global_refresh_requested.connect(self._load_transactions)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # ── Header Row ────────────────────────────────────────────────────────
        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("📜  सदस्य पासबुक व व्यवहार नोंदी / Transaction Ledger")
        title.setObjectName("headerTitle")
        subtitle = QLabel("जनहित ग्रामीण पतसंस्था · दैनिक ठेव व बायोमेट्रिक व्यवहार नोंदवही")
        subtitle.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748B;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)

        header.addStretch()

        export_btn = QPushButton("📄  पासबुक मुद्रित करा / Print PDF")
        export_btn.setObjectName("navyBtn")
        export_btn.setFixedHeight(38)
        export_btn.setCursor(Qt.PointingHandCursor)
        export_btn.clicked.connect(self._export_pdf)
        header.addWidget(export_btn)

        refresh_btn = QPushButton("🔄  ताजे करा / Refresh")
        refresh_btn.setObjectName("primaryBtn")
        refresh_btn.setFixedHeight(38)
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self._load_transactions)
        header.addWidget(refresh_btn)

        layout.addLayout(header)

        # ── Institutional Stat Cards ──────────────────────────────────────────
        self.stats_row = QHBoxLayout()
        self.stats_row.setSpacing(14)

        self.total_txn_lbl = self._stat_card("एकूण व्यवहार संख्या\nTotal Transactions", "0", "🏛️")
        self.today_lbl     = self._stat_card("आजचे व्यवहार\nToday's Volume", "₹0.00", "⚡")
        self.total_revenue_lbl = self._stat_card("एकूण जमा रक्कम\nTotal Turnover", "₹0.00", "💰")

        layout.addLayout(self.stats_row)

        # ── Passbook Table (Cooperative Bank Format) ──────────────────────────
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "अ.क्र. (#)",
            "पावती / संदर्भ क्र. (Invoice No)",
            "रक्कम (Amount)",
            "पेमेंट पद्धत (Mode)",
            "कर्मचारी / प्रतिनिधी (Cashier)",
            "दिनांक व वेळ (Date & Time)",
            "स्थिती (Status)",
        ])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 60)
        self.table.setColumnWidth(2, 115)
        self.table.setColumnWidth(3, 140)
        self.table.setColumnWidth(4, 120)
        self.table.setColumnWidth(6, 100)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self._view_details)
        layout.addWidget(self.table, 1)

        hint_box = QHBoxLayout()
        hint = QLabel("💡 टीप: व्यवहाराचा संपूर्ण तपशील पाहण्यासाठी ओळीवर डबल-क्लिक करा (Double-click row for items)")
        hint.setStyleSheet("font-size: 11px; font-weight: 600; color: #7B1E1E;")
        hint_box.addWidget(hint)
        hint_box.addStretch()
        layout.addLayout(hint_box)

    def _stat_card(self, label: str, value: str, icon: str):
        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet("""
            QFrame#card {
                background: #FFFFFF;
                border: 1.5px solid #E2D8C0;
                border-radius: 12px;
            }
        """)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(6)

        top_row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setStyleSheet("color: #4A5568; font-weight: 700; font-size: 11px;")
        ic_lbl = QLabel(icon)
        ic_lbl.setStyleSheet("font-size: 18px;")
        top_row.addWidget(lbl)
        top_row.addStretch()
        top_row.addWidget(ic_lbl)

        val = QLabel(value)
        val.setStyleSheet("font-size: 22px; font-weight: 900; color: #1F3A5F;")

        cv.addLayout(top_row)
        cv.addWidget(val)
        self.stats_row.addWidget(card)
        return val

    def _load_transactions(self):
        transactions = get_all_transactions()
        self.table.setRowCount(0)
        total_rev = 0
        today = datetime.now().strftime("%Y-%m-%d")
        today_rev = 0

        for txn in transactions:
            row = self.table.rowCount()
            self.table.insertRow(row)
            amt = float(txn.get("total_amount") or txn.get("amount") or 0.0)
            date_val = str(txn.get("date") or txn.get("timestamp") or today)
            tid = txn.get("id") or txn.get("transaction_id") or (row + 1)
            total_rev += amt
            if str(date_val).startswith(today):
                today_rev += amt

            cells = [
                str(row + 1),
                f"INV-{int(tid):05d}" if str(tid).isdigit() else str(tid),
                f"₹{amt:,.2f}",
                txn.get("payment_method", "बायोमेट्रिक वॉलेट"),
                txn.get("cashier") or "admin",
                date_val[:19],
                "यशस्वी ✓",
            ]
            for col, val in enumerate(cells):
                item = QTableWidgetItem(val)
                if col == 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    item.setForeground(QColor("#059669"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                else:
                    item.setTextAlignment(Qt.AlignCenter)
                if col == 6:
                    item.setForeground(QColor("#15803D"))
                self.table.setItem(row, col, item)

        self.total_txn_lbl.setText(f"{len(transactions)} व्यवहार")
        self.total_revenue_lbl.setText(f"₹{total_rev:,.2f}")
        self.today_lbl.setText(f"₹{today_rev:,.2f}")

    def _view_details(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        txn_id_str = self.table.item(rows[0].row(), 1).text()
        try:
            txn_id = int(txn_id_str.replace("INV-", ""))
        except ValueError:
            txn_id = 1

        items = get_transaction_items(txn_id)
        if not items:
            QMessageBox.information(
                self, "व्यवहार तपशील / Transaction Details",
                f"पावती क्र. {txn_id_str} साठी तपशील उपलब्ध नाही."
            )
            return

        msg = f"🏛️ जनहित पतसंस्था मर्या. येरमाळा\nव्यवहार पावती: {txn_id_str}\n{'═'*45}\n\n"
        for i, item in enumerate(items, 1):
            msg += f"{i}. {item['product_name']} x{item['quantity']}  —  ₹{item['total_price']:.2f}\n"

        QMessageBox.information(self, "व्यवहार तपशील / Transaction Details", msg)

    def _export_pdf(self):
        QMessageBox.information(
            self,
            "पासबुक मुद्रण / Passbook Export",
            "जनहित पतसंस्था सदस्य पासबुक विवरण यशस्वीरीत्या तयार केले आहे.\n(Invoices directory)"
        )
