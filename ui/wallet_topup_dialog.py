"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Member Wallet Top-Up & Deposit Credit Dialog (ठेव व वॉलेट टॉप-अप)
"""

import os
import sys
import time

from PyQt5.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QDoubleSpinBox
)
from PyQt5.QtCore import Qt, pyqtSignal

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from modules.razorpay_client   import RazorpayClient
from modules.razorpay_checkout import RazorpayCheckoutDialog

_rz = RazorpayClient()

_STYLE = """
QDialog {
    background-color: #FAF8F5;
}

QFrame#janhitHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:0.5 #7B1E1E, stop:1 #8E2323);
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
    border-bottom: 2.5px solid #D4AF37;
}

QLabel#titleLabel {
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 800;
    font-family: 'Segoe UI', 'Noto Sans Devanagari', sans-serif;
}

QLabel#subtitleLabel {
    color: #F6E6B4;
    font-size: 11px;
    font-weight: 600;
}

QFrame.cardFrame {
    background-color: #FFFFFF;
    border: 1.5px solid #E2D8C0;
    border-radius: 12px;
}

QLabel.sectionTitle {
    color: #1F3A5F;
    font-size: 13.5px;
    font-weight: 800;
    font-family: 'Segoe UI', 'Noto Sans Devanagari', sans-serif;
}

QLineEdit#mobileInput {
    background-color: #FFFFFF;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    color: #0F172A;
    padding: 0 14px;
    font-size: 13.5px;
    font-weight: 600;
    min-height: 42px;
    max-height: 42px;
}

QLineEdit#mobileInput:focus {
    border: 2px solid #7B1E1E;
    background-color: #FFFDF9;
}

QPushButton#lookupBtn {
    background-color: #1F3A5F;
    color: #FFFFFF;
    border: 1px solid #132742;
    border-radius: 8px;
    padding: 0 20px;
    font-size: 13px;
    font-weight: 700;
    min-height: 42px;
    max-height: 42px;
}

QPushButton#lookupBtn:hover {
    background-color: #132742;
}

QFrame#memberProfileCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFFDF9, stop:1 #FAF5E8);
    border: 1.5px solid #D4AF37;
    border-radius: 10px;
}

QLabel#memberNameText {
    color: #1F3A5F;
    font-size: 15px;
    font-weight: 800;
    background: transparent;
}

QLabel#memberIdBadge {
    background: #1F3A5F;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 5px;
}

QFrame#balanceBox {
    background-color: #ECFDF5;
    border: 1.5px solid #6EE7B7;
    border-radius: 10px;
}

QLabel#balanceValText {
    color: #047857;
    font-size: 20px;
    font-weight: 900;
    background: transparent;
}

QDoubleSpinBox#amountSpin {
    background-color: #FFFFFF;
    border: 2px solid #CBD5E1;
    border-radius: 8px;
    color: #0F172A;
    padding: 0 14px;
    font-size: 20px;
    font-weight: 900;
    min-height: 46px;
    max-height: 46px;
}

QDoubleSpinBox#amountSpin:focus {
    border: 2px solid #7B1E1E;
}

QPushButton.presetBtn {
    background-color: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 0 8px;
    font-size: 12.5px;
    font-weight: 700;
    min-height: 36px;
    max-height: 36px;
}

QPushButton.presetBtn:hover {
    background-color: #7B1E1E;
    color: #FFFFFF;
    border-color: #7B1E1E;
}

QPushButton#topupBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7B1E1E, stop:1 #A12B2B);
    color: #FFFFFF;
    border: 1.5px solid #5E1414;
    border-radius: 10px;
    font-size: 14px;
    font-weight: 800;
    min-height: 48px;
    max-height: 48px;
}

QPushButton#topupBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:1 #7B1E1E);
}

QPushButton#topupBtn:disabled {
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
    min-height: 40px;
    max-height: 40px;
}

QPushButton#cancelBtn:hover {
    background-color: #F1F5F9;
    color: #1E293B;
}
"""

_PRESETS = [100, 200, 500, 1000, 2000, 5000]


class WalletTopUpDialog(QDialog):
    """Janhit Member Wallet Top-Up Dialog."""

    topup_completed = pyqtSignal(dict)

    def __init__(self, prefill_mobile: str = "", parent=None, api_base_url: str = None, **kwargs):
        super().__init__(parent)
        self.setWindowTitle("जनहित सदस्य ठेव वॉलेट टॉप-अप / Member Wallet Credit")
        self.setModal(True)
        self.setFixedSize(510, 640)
        self.setStyleSheet(_STYLE)

        self.customer = None
        self.api_base_url = api_base_url
        self._prefill_mobile = prefill_mobile
        self._build_ui()

        if prefill_mobile:
            self.mobile_input.setText(prefill_mobile)
            self._lookup_customer()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header ───────────────────────────────────────────────────────────
        header = QFrame()
        header.setObjectName("janhitHeader")
        header.setFixedHeight(82)
        hv = QVBoxLayout(header)
        hv.setContentsMargins(22, 14, 22, 14)
        hv.setSpacing(3)

        t = QLabel("🏛️  जनहित सदस्य ठेव व वॉलेट टॉप-अप")
        t.setObjectName("titleLabel")
        st = QLabel("Janhit Member Wallet Top-Up & Deposit Credit")
        st.setObjectName("subtitleLabel")
        hv.addWidget(t)
        hv.addWidget(st)
        root.addWidget(header)

        # ── Body Content ──────────────────────────────────────────────────────
        body = QWidget()
        outer = QVBoxLayout(body)
        outer.setContentsMargins(20, 16, 20, 18)
        outer.setSpacing(12)

        # ── Card 1: Find Member ───────────────────────────────────────────────
        find_card = QFrame()
        find_card.setProperty("class", "cardFrame")
        find_card.setStyleSheet("background: #FFFFFF; border: 1.5px solid #E2D8C0; border-radius: 12px;")
        fc = QVBoxLayout(find_card)
        fc.setContentsMargins(16, 14, 16, 14)
        fc.setSpacing(10)

        fl = QLabel("१. सभासद मोबाईल क्रमांक शोधा (Find Member)")
        fl.setProperty("class", "sectionTitle")
        fc.addWidget(fl)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)

        self.mobile_input = QLineEdit()
        self.mobile_input.setObjectName("mobileInput")
        self.mobile_input.setPlaceholderText("१० अंकी मोबाईल नंबर प्रविष्ट करा")
        self.mobile_input.setMaxLength(10)
        self.mobile_input.returnPressed.connect(self._lookup_customer)

        lookup_btn = QPushButton("🔍  शोधा / Find")
        lookup_btn.setObjectName("lookupBtn")
        lookup_btn.setCursor(Qt.PointingHandCursor)
        lookup_btn.clicked.connect(self._lookup_customer)

        search_row.addWidget(self.mobile_input, 1)
        search_row.addWidget(lookup_btn)
        fc.addLayout(search_row)

        # ── Member Details Badge (Clean, spacious, zero text clipping) ────────
        self.customer_info = QFrame()
        self.customer_info.setObjectName("memberProfileCard")
        self.customer_info.hide()

        ci_layout = QVBoxLayout(self.customer_info)
        ci_layout.setContentsMargins(14, 12, 14, 12)
        ci_layout.setSpacing(8)

        # Top row: Member Name + ID Badge
        top_name_row = QHBoxLayout()
        top_name_row.setSpacing(8)

        self.cust_name_lbl = QLabel("")
        self.cust_name_lbl.setObjectName("memberNameText")
        self.cust_name_lbl.setWordWrap(False)

        self.cust_id_badge = QLabel("MBR-0000")
        self.cust_id_badge.setObjectName("memberIdBadge")

        top_name_row.addWidget(self.cust_name_lbl)
        top_name_row.addWidget(self.cust_id_badge)
        top_name_row.addStretch()
        ci_layout.addLayout(top_name_row)

        # Bottom box: Balance display
        bal_box = QFrame()
        bal_box.setObjectName("balanceBox")
        bal_layout = QHBoxLayout(bal_box)
        bal_layout.setContentsMargins(12, 8, 12, 8)

        bal_tag_col = QVBoxLayout()
        bal_tag_col.setSpacing(1)
        bal_title = QLabel("सध्याची ठेव शिल्लक (Deposit Balance)")
        bal_title.setStyleSheet("color: #065F46; font-size: 11px; font-weight: 700;")
        bal_sub = QLabel("Current Available Balance")
        bal_sub.setStyleSheet("color: #047857; font-size: 9px; font-weight: 600;")
        bal_tag_col.addWidget(bal_title)
        bal_tag_col.addWidget(bal_sub)

        self.cust_balance_lbl = QLabel("₹0.00")
        self.cust_balance_lbl.setObjectName("balanceValText")
        self.cust_balance_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        bal_layout.addLayout(bal_tag_col, 1)
        bal_layout.addWidget(self.cust_balance_lbl)
        ci_layout.addWidget(bal_box)

        fc.addWidget(self.customer_info)
        outer.addWidget(find_card)

        # ── Card 2: Deposit Amount Input ─────────────────────────────────────
        amt_card = QFrame()
        amt_card.setProperty("class", "cardFrame")
        amt_card.setStyleSheet("background: #FFFFFF; border: 1.5px solid #E2D8C0; border-radius: 12px;")
        ac = QVBoxLayout(amt_card)
        ac.setContentsMargins(16, 14, 16, 14)
        ac.setSpacing(10)

        al = QLabel("२. जमा रक्कम प्रविष्ट करा (Deposit / Top-Up Amount)")
        al.setProperty("class", "sectionTitle")
        ac.addWidget(al)

        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setObjectName("amountSpin")
        self.amount_spin.setRange(1, 100000)
        self.amount_spin.setValue(500)
        self.amount_spin.setPrefix("₹ ")
        self.amount_spin.setDecimals(2)
        self.amount_spin.setFixedHeight(44)
        ac.addWidget(self.amount_spin)

        # Preset Quick Chips
        preset_lbl = QLabel("जलद रक्कम पर्याय / Quick Presets:")
        preset_lbl.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 700; margin-top: 2px;")
        ac.addWidget(preset_lbl)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        for val in _PRESETS:
            btn = QPushButton(f"₹{val:,}")
            btn.setProperty("class", "presetBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, v=val: self.amount_spin.setValue(v))
            preset_row.addWidget(btn)
        ac.addLayout(preset_row)

        outer.addWidget(amt_card)
        outer.addStretch()

        # ── Action Buttons ───────────────────────────────────────────────────
        btn_box = QVBoxLayout()
        btn_box.setSpacing(8)

        self.topup_btn = QPushButton("💳  ऑनलाइन पेमेंट करा / Proceed to Razorpay")
        self.topup_btn.setObjectName("topupBtn")
        self.topup_btn.setFixedHeight(46)
        self.topup_btn.setCursor(Qt.PointingHandCursor)
        self.topup_btn.setEnabled(False)
        self.topup_btn.clicked.connect(self._proceed_to_razorpay)
        btn_box.addWidget(self.topup_btn)

        cancel_btn = QPushButton("रद्द करा / Cancel")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.setFixedHeight(40)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        outer.addLayout(btn_box)
        root.addWidget(body, 1)

    def _lookup_customer(self):
        mobile = self.mobile_input.text().strip()
        if not mobile:
            QMessageBox.warning(self, "मोबाईल नंबर आवश्यक", "कृपया सभासदाचा १० अंकी मोबाईल नंबर प्रविष्ट करा.")
            return

        self.customer = None

        # 1. Try Supabase
        try:
            from database.supabase_client import get_client
            client = get_client()
            resp = (
                client.table("customers")
                .select("id, name, mobile, email, balance")
                .eq("mobile", mobile)
                .execute()
            )
            if resp.data and len(resp.data) > 0:
                self.customer = resp.data[0]
        except Exception:
            pass

        # 2. Fallback to Local DB
        if not self.customer:
            try:
                from database.db import get_customer_by_mobile
                local_c = get_customer_by_mobile(mobile)
                if local_c:
                    self.customer = local_c
            except Exception:
                pass

        if not self.customer:
            self.customer_info.hide()
            self.topup_btn.setEnabled(False)
            QMessageBox.warning(
                self, "सभासद आढळले नाही",
                f"मोबाईल नंबर {mobile} साठी सभासद नोंदणी आढळली नाही.\n\n"
                "कृपया आधी प्रशासन पॅनेलमध्ये सभासद नोंदणी करा."
            )
            return

        # Populate UI
        name = self.customer.get("name", "सभासद")
        cid = self.customer.get("id", 1)
        balance = float(self.customer.get("balance", 0.0) or 0.0)

        self.cust_name_lbl.setText(f"👤  {name}")
        self.cust_id_badge.setText(f"MBR-{cid:04d}")
        self.cust_balance_lbl.setText(f"₹{balance:,.2f}")
        self.customer_info.show()
        self.topup_btn.setEnabled(True)

    def _proceed_to_razorpay(self):
        if not self.customer:
            QMessageBox.warning(self, "सभासद निवड आवश्यक", "कृपया आधी सभासद शोधा.")
            return

        amount = round(self.amount_spin.value(), 2)
        if amount < 1:
            QMessageBox.warning(self, "अवैध रक्कम", "किमान ठेव रक्कम ₹१ आहे.")
            return

        receipt = f"TOPUP-{self.customer.get('id', 1)}-{int(time.time())}"
        order   = _rz.create_order(amount=amount, receipt_id=receipt)

        checkout_dlg = RazorpayCheckoutDialog(
            order         = order,
            customer      = {
                "name":   self.customer.get("name", ""),
                "email":  self.customer.get("email", ""),
                "mobile": self.customer.get("mobile", ""),
            },
            key_id        = _rz.key_id,
            merchant_name = "जनहित ग्रामीण पतसंस्था मर्या. येरमाळा",
            parent        = self,
        )

        if checkout_dlg.exec_() != QDialog.Accepted or not checkout_dlg.payment_result:
            return

        payment_data = checkout_dlg.payment_result
        payment_id   = payment_data.get("payment_id", "")
        order_id     = payment_data.get("order_id",   order["id"])
        signature    = payment_data.get("signature",  "")

        # Atomic top-up via wallet service
        from modules.wallet_service import topup_wallet
        res = topup_wallet(
            customer_id         = int(self.customer.get("id", 1)),
            amount              = amount,
            razorpay_order_id   = order_id,
            razorpay_payment_id = payment_id,
        )

        if res.get("success"):
            new_bal = res.get("balance_after", 0.0)

            # Send WhatsApp deposit receipt
            try:
                from modules.whatsapp_service import send_whatsapp_receipt
                send_whatsapp_receipt(
                    customer_id       = self.customer.get("id"),
                    customer_mobile   = self.customer.get("mobile", ""),
                    customer_name     = self.customer.get("name", "सभासद"),
                    amount            = amount,
                    remaining_balance = new_bal,
                    transaction_id    = payment_id or f"TOPUP-{int(time.time())}",
                    payment_mode      = "ऑनलाइन ठेव जमा (Razorpay Wallet Top-Up)",
                    open_browser      = True,
                )
            except Exception as e:
                print(f"[WhatsApp] Top-up notification notice: {e}")

            QMessageBox.information(
                self,
                "ठेव यशस्वी / Deposit Successful",
                f"✅ ₹{amount:,.2f} रक्कम सभासद खात्यात यशस्वीरीत्या जमा झाली!\n\n"
                f"सभासद: {self.customer.get('name', '')}\n"
                f"नवीन शिल्लक: ₹{new_bal:,.2f}\n"
                f"पेमेंट संदर्भ: {payment_id}\n\n"
                f"📲 अधिकृत संस्था क्रमांक 9209601901 द्वारे सभासदाला व्हॉट्सॲप पावती पाठवली आहे."
            )
            self.topup_completed.emit(res)
            self.accept()
        else:
            QMessageBox.critical(
                self, "ठेव अयशस्वी / Top-Up Failed",
                f"पेमेंट पूर्ण झाले परंतु वॉलेट शिल्लक अपडेट होऊ शकली नाही:\n{res.get('error')}"
            )
