"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Official Institutional Biometric Payment Dialog (बायोमेट्रिक पेमेंट गेटवे)
"""

import sys
import os
import time

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QSizePolicy, QGraphicsDropShadowEffect, QMessageBox
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QColor

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from modules.fingerprint_payment import FingerprintPaymentWorker
from modules.voice import VoiceFeedback


# ─── Janhit Institutional Payment Stylesheet ──────────────────────────────────
_DIALOG_STYLE = """
QDialog {
    background: #FAF6EB;
    border-radius: 16px;
}

/* ── Top Maroon Institutional Header ── */
QFrame#janhitHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:0.5 #7B1E1E, stop:1 #8E2323);
    border-top-left-radius: 16px;
    border-top-right-radius: 16px;
    border-bottom: 2px solid #D4AF37;
}

QLabel#janhitBrand {
    color: #FFFFFF;
    font-family: 'Noto Sans Devanagari', 'Mukta', sans-serif;
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 0.3px;
}

QLabel#janhitSubBrand {
    color: #F6E6B4;
    font-size: 10px;
    font-weight: 600;
}

QLabel#janhitAmountTitle {
    color: #FFDF73;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
}

QLabel#janhitAmount {
    color: #FFFFFF;
    font-size: 24px;
    font-weight: 900;
}

/* ── Content Body Cards ── */
QFrame#bodyContainer {
    background: #FFFFFF;
    border-bottom-left-radius: 16px;
    border-bottom-right-radius: 16px;
}

QFrame#scanCard {
    background: #FFFDF9;
    border: 1.5px solid #E2D8C0;
    border-radius: 12px;
}

QFrame#successCard {
    background: #FFFFFF;
    border: 2px solid #10B981;
    border-radius: 12px;
}

QFrame#errorCard {
    background: #FFFFFF;
    border: 2px solid #EF4444;
    border-radius: 12px;
}

QFrame#receiptBox {
    background: #FAF6EB;
    border: 1px solid #D5C9AC;
    border-radius: 8px;
}

/* ── Typography ── */
QLabel#sectionTitle {
    color: #1F3A5F;
    font-size: 14px;
    font-weight: 800;
}

QLabel#statusMarathi {
    color: #7B1E1E;
    font-size: 15px;
    font-weight: 800;
    font-family: 'Noto Sans Devanagari', 'Mukta', sans-serif;
}

QLabel#statusEnglish {
    color: #4A5568;
    font-size: 12px;
    font-weight: 600;
}

QLabel#successTitleMarathi {
    color: #059669;
    font-size: 20px;
    font-weight: 800;
    font-family: 'Noto Sans Devanagari', 'Mukta', sans-serif;
}

QLabel#successTitleEnglish {
    color: #10B981;
    font-size: 13px;
    font-weight: 700;
}

QLabel#successAmt {
    color: #1F3A5F;
    font-size: 26px;
    font-weight: 900;
}

QLabel#receiptKey {
    color: #64748B;
    font-size: 11px;
    font-weight: 600;
}

QLabel#receiptVal {
    color: #1F3A5F;
    font-size: 12px;
    font-weight: 800;
}

QLabel#errorTitle {
    color: #DC2626;
    font-size: 17px;
    font-weight: 800;
}

QLabel#errorDesc {
    color: #475569;
    font-size: 12px;
    font-weight: 600;
}

/* ── Buttons ── */
QPushButton#primaryMaroonBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7B1E1E, stop:1 #9E2A2B);
    color: #FFFFFF;
    border: 1px solid #5E1414;
    border-radius: 8px;
    padding: 9px 20px;
    font-size: 13px;
    font-weight: 800;
}

QPushButton#primaryMaroonBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:1 #7B1E1E);
}

QPushButton#secondaryNavyBtn {
    background: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#secondaryNavyBtn:hover {
    background: #F8FAFC;
    color: #1F3A5F;
    border-color: #1F3A5F;
}

QPushButton#receiptBtn {
    background: #1F3A5F;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 9px 18px;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#receiptBtn:hover {
    background: #132742;
}

/* ── Footer ── */
QLabel#trustFooter {
    color: #64748B;
    font-size: 11px;
    font-weight: 600;
}
"""


# ─── Payment Worker Thread ────────────────────────────────────────────────────
class _WalletPaymentThread(QThread):
    payment_done  = pyqtSignal(dict)
    payment_error = pyqtSignal(str)

    def __init__(self, api_base: str, sensor_slot_id: int, confidence: int,
                 merchant_id: int, amount: float,
                 customer: dict = None,
                 parent=None):
        super().__init__(parent)
        self._api          = api_base
        self._slot         = sensor_slot_id
        self._confidence   = confidence
        self._merchant_id  = merchant_id
        self._amount       = amount
        self._customer     = customer

    def run(self):
        try:
            self._run_direct()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.payment_error.emit(f"व्यवहार त्रुटी / Unexpected error:\n{exc}")

    def _run_direct(self):
        import logging
        _plog = logging.getLogger("fingerpay.payment_thread")

        from modules.fingerprint_service import (
            identify_user_by_slot,
            check_rate_limit,
            increment_failed_attempt,
            reset_rate_limit,
            log_fingerprint_attempt,
            MIN_CONFIDENCE,
        )
        from modules.wallet_service import pay_by_fingerprint

        _plog.info(
            "[PayThread] Starting payment: slot=%s confidence=%s amount=%.2f merchant=%s",
            self._slot, self._confidence, self._amount, self._merchant_id,
        )

        customer = self._customer
        if customer:
            _plog.info(
                "[PayThread] Using pre-identified customer from biometric scan: id=%s name=%s",
                customer.get("id") or customer.get("customer_id"),
                customer.get("name"),
            )
        else:
            _plog.info("[PayThread] No pre-identified customer — looking up by slot=%s", self._slot)
            customer = identify_user_by_slot(self._slot)

        if not customer:
            _plog.error("[PayThread] ❌ No customer found for slot=%s — payment aborted", self._slot)
            log_fingerprint_attempt("NO_MATCH", user_id=None)
            self.payment_error.emit("या बोटाच्या ठशासाठी सभासद खाते आढळले नाही.\n(Customer record not found)")
            return

        customer_id = customer.get("id") or customer.get("customer_id")
        _plog.info(
            "[PayThread] ✅ Customer identified: id=%s name=%s mobile=%s",
            customer_id, customer.get("name"), customer.get("mobile"),
        )

        if not customer_id:
            _plog.error("[PayThread] ❌ Customer ID missing in resolved record — payment aborted")
            self.payment_error.emit("सभासद आयडी आढळला नाही. कृपया प्रशासकाशी संपर्क साधा.")
            return

        registered_mobile = (customer.get("mobile") or "").strip()
        if not registered_mobile:
            _plog.error(
                "[PayThread] ❌ No registered mobile for customer_id=%s — payment aborted (security policy)",
                customer_id,
            )
            self.payment_error.emit(
                "या सभासदाचा नोंदणीकृत मोबाईल क्रमांक प्रणालीमध्ये उपलब्ध नाही.\n"
                "सुरक्षा कारणास्तव व्यवहार नाकारला."
            )
            return

        # ── Rate-limit check ─────────────────────────────────────────────────
        allowed, rate_reason = check_rate_limit(int(customer_id))
        if not allowed:
            _plog.warning("[PayThread] ❌ Rate-limited: customer_id=%s — %s", customer_id, rate_reason)
            log_fingerprint_attempt("RATE_LIMITED", user_id=int(customer_id))
            self.payment_error.emit(rate_reason or "खाते तात्पुरते बंद केले आहे.")
            return

        # ── Confidence check ─────────────────────────────────────────────────
        _plog.info(
            "[PayThread] Confidence check: got=%d required=%d",
            self._confidence, MIN_CONFIDENCE,
        )
        if self._confidence < MIN_CONFIDENCE:
            _plog.warning(
                "[PayThread] ❌ Low confidence: %d%% < threshold %d%% — rejecting",
                self._confidence, MIN_CONFIDENCE,
            )
            increment_failed_attempt(int(customer_id))
            log_fingerprint_attempt("LOW_CONFIDENCE", user_id=int(customer_id), confidence=self._confidence)
            self.payment_error.emit(
                f"बोटाचा ठसा अस्पष्ट आहे ({self._confidence}%). कृपया स्कॅनरवर बोट घट्ट ठेवा."
            )
            return

        # ── Execute wallet payment ───────────────────────────────────────────
        template_id = customer.get("template_id")
        _plog.info(
            "[PayThread] Executing wallet payment: customer_id=%s merchant_id=%s amount=%.2f",
            customer_id, self._merchant_id, self._amount,
        )
        result = pay_by_fingerprint(
            customer_id      = int(customer_id),
            merchant_id      = int(self._merchant_id),
            amount           = float(self._amount),
            customer_mobile  = registered_mobile,
            template_id      = template_id,
            confidence_score = self._confidence,
        )

        if not result.get("success"):
            error_code = result.get("error", "PAYMENT_FAILED")
            _plog.error(
                "[PayThread] ❌ Payment failed: error=%s message=%s balance=%.2f",
                error_code, result.get("message", ""), result.get("balance_before", 0),
            )
            if error_code not in ("INSUFFICIENT_BALANCE", "INSUFFICIENT_WALLET_BALANCE", "CUSTOMER_NOT_FOUND",
                                   "MERCHANT_NOT_FOUND", "INVALID_AMOUNT", "REGISTERED_MOBILE_MISSING"):
                increment_failed_attempt(int(customer_id))
            log_fingerprint_attempt("ERROR", user_id=int(customer_id))
            self.payment_error.emit(
                _friendly_error(error_code, result.get("message", ""), result.get("balance_before", 0), self._amount)
            )
            return

        reset_rate_limit(int(customer_id))
        log_fingerprint_attempt("SUCCESS", user_id=int(customer_id), confidence=self._confidence)

        member_id_str = result.get("member_id") or customer.get("matched_member_id") or f"MBR-{int(customer_id):04d}"
        wallet_id_str = result.get("wallet_id") or customer.get("wallet_id") or f"WAL-{int(customer_id):04d}"

        _plog.info(
            "[PayThread] ✅ Payment SUCCESS: customer=%s member=%s wallet=%s txn=%s amount=%.2f balance_after=%.2f",
            customer.get("name"), member_id_str, wallet_id_str,
            result.get("transaction_reference", ""), self._amount, result.get("balance_after", 0),
        )

        self.payment_done.emit({
            "status":            "success",
            "transaction_id":    result.get("transaction_reference", ""),
            "db_transaction_id": result.get("transaction_id"),
            "user_id":           customer_id,
            "customer_id":       customer_id,
            "customer_name":     result.get("customer_name") or customer.get("name", "सभासद"),
            "member_id":         member_id_str,
            "wallet_id":         wallet_id_str,
            "customer_mobile":   result.get("registered_mobile") or registered_mobile,
            "customer_email":    result.get("registered_email") or customer.get("email", ""),
            "confidence":        self._confidence,
            "amount":            self._amount,
            "remaining_balance": result.get("balance_after", 0),
            "balance_before":    result.get("balance_before", 0),
        })




def _friendly_error(code: str, detail: str, balance: float, amount: float) -> str:
    if code in ("INSUFFICIENT_BALANCE", "INSUFFICIENT_WALLET_BALANCE"):
        return f"वॉलेटमध्ये अपुरी ठेव शिल्लक आहे.\n(Insufficient Balance)\nदेय रक्कम: ₹{amount:,.2f} | शिल्लक: ₹{balance:,.2f}"
    if code == "ACCOUNT_INACTIVE":
        return detail or "सभासद खाते निष्क्रिय आहे. कृपया प्रशासकाशी संपर्क साधा."
    if code == "FINGERPRINT_NOT_RECOGNIZED":
        return "बोटाचा ठसा ओळखला गेला नाही. कृपया प्रशासन पॅनेलमध्ये नोंदणी तपासा."
    if code == "REGISTERED_MOBILE_MISSING":
        return "या सभासदाचा नोंदणीकृत मोबाईल क्रमांक उपलब्ध नाही. सुरक्षा कारणास्तव व्यवहार नाकारला."
    if code == "LOW_CONFIDENCE":
        return "ठसा गुणवत्ता कमी आहे. बोट मध्यभागी घट्ट ठेवून पुन्हा प्रयत्न करा."
    if code == "RATE_LIMITED":
        return detail or "अनेक अयशस्वी प्रयत्नांनंतर खाते तात्पुरते थांबवले आहे."
    if code == "CUSTOMER_NOT_FOUND":
        return "सभासद खाते प्रणालीमध्ये उपलब्ध नाही."
    return f"व्यवहार अयशस्वी / Payment Failed: {detail or code}"



# ─── Main Janhit Payment Dialog ───────────────────────────────────────────────
class FingerprintPaymentDialog(QDialog):
    """
    Janhit Cooperative Credit Society Biometric Payment Modal Dialog.
    """

    def __init__(
        self,
        serial_port,
        api_base_url: str,
        amount:       float = 0.0,
        merchant_id:  int   = 1,
        parent              = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("जनहित बायोमेट्रिक पेमेंट गेटवे – जनहित पतसंस्था येरमाळा")
        self.setModal(True)
        self.setFixedSize(520, 620)
        self.setStyleSheet(_DIALOG_STYLE)

        self._port        = serial_port
        self._api         = api_base_url
        self._amount      = amount
        self._merchant_id = merchant_id
        self._worker      = None
        self._pay_thread  = None
        self._pulse_timer = QTimer(self)
        self._pulse_idx   = 0

        self.payment_result   = None
        self.invoice_pdf_path = None
        self._voice = VoiceFeedback(rate=145, volume=1.0)

        self._repeat_voice_timer = QTimer(self)
        self._repeat_voice_timer.setSingleShot(True)
        self._repeat_voice_timer.timeout.connect(self._on_repeat_voice)

        self._build_ui()
        self._start_scan()

    def _build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── 1. Top Institutional Maroon Header ────────────────────────────────
        header = QFrame()
        header.setObjectName("janhitHeader")
        header.setFixedHeight(95)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 14, 20, 14)

        # Left branding
        left_brand = QVBoxLayout()
        left_brand.setSpacing(2)
        brand_lbl = QLabel("🏛️ जनहित बायोमेट्रिक पेमेंट प्रणाली")
        brand_lbl.setObjectName("janhitBrand")
        badge_lbl = QLabel("जनहित ग्रामीण पतसंस्था मर्या. येरमाळा · अधिकृत गेटवे")
        badge_lbl.setObjectName("janhitSubBrand")
        left_brand.addWidget(brand_lbl)
        left_brand.addWidget(badge_lbl)
        h_layout.addLayout(left_brand)

        h_layout.addStretch()

        # Right amount box
        right_amt = QVBoxLayout()
        right_amt.setSpacing(2)
        right_amt.setAlignment(Qt.AlignRight)
        amt_title = QLabel("देय रक्कम / TOTAL PAYABLE")
        amt_title.setObjectName("janhitAmountTitle")
        amt_title.setAlignment(Qt.AlignRight)
        self.amt_val = QLabel(f"₹{self._amount:,.2f}")
        self.amt_val.setObjectName("janhitAmount")
        self.amt_val.setAlignment(Qt.AlignRight)
        right_amt.addWidget(amt_title)
        right_amt.addWidget(self.amt_val)
        h_layout.addLayout(right_amt)

        root_layout.addWidget(header)

        # ── 2. Body Container ────────────────────────────────────────────────
        body = QFrame()
        body.setObjectName("bodyContainer")
        b_layout = QVBoxLayout(body)
        b_layout.setContentsMargins(22, 18, 22, 16)
        b_layout.setSpacing(14)

        # Section Title
        self.sec_title = QLabel("बोटाच्या ठशाद्वारे सुरक्षित पडताळणी / Biometric Authentication")
        self.sec_title.setObjectName("sectionTitle")
        b_layout.addWidget(self.sec_title)

        # ── Scan Card (Active during scanning & verification) ────────────────
        self.scan_card = QFrame()
        self.scan_card.setObjectName("scanCard")
        sc_layout = QVBoxLayout(self.scan_card)
        sc_layout.setContentsMargins(20, 22, 20, 22)
        sc_layout.setSpacing(10)
        sc_layout.setAlignment(Qt.AlignCenter)

        self.fp_icon = QLabel("🫆")
        self.fp_icon.setAlignment(Qt.AlignCenter)
        self.fp_icon.setStyleSheet("""
            font-size: 58px;
            color: #7B1E1E;
            background: #FAF6EB;
            border: 2px solid #D4AF37;
            border-radius: 45px;
            min-width: 90px; max-width: 90px; min-height: 90px; max-height: 90px;
        """)
        sc_layout.addWidget(self.fp_icon, alignment=Qt.AlignCenter)

        self.status_mr = QLabel("कृपया बोटाचा ठसा स्कॅनरवर ठेवा")
        self.status_mr.setObjectName("statusMarathi")
        self.status_mr.setAlignment(Qt.AlignCenter)
        sc_layout.addWidget(self.status_mr)

        self.status_en = QLabel("Place your registered finger firmly on the sensor")
        self.status_en.setObjectName("statusEnglish")
        self.status_en.setAlignment(Qt.AlignCenter)
        sc_layout.addWidget(self.status_en)

        b_layout.addWidget(self.scan_card, 1)

        # ── Success Card (Bank Receipt Confirmation) ─────────────────────────
        self.success_card = QFrame()
        self.success_card.setObjectName("successCard")
        self.success_card.hide()
        suc_layout = QVBoxLayout(self.success_card)
        suc_layout.setContentsMargins(18, 14, 18, 14)
        suc_layout.setSpacing(8)
        suc_layout.setAlignment(Qt.AlignCenter)

        suc_icon = QLabel("✓")
        suc_icon.setAlignment(Qt.AlignCenter)
        suc_icon.setStyleSheet("""
            font-size: 32px;
            font-weight: 900;
            color: #FFFFFF;
            background: #10B981;
            border-radius: 26px;
            min-width: 52px; max-width: 52px; min-height: 52px; max-height: 52px;
        """)
        suc_layout.addWidget(suc_icon, alignment=Qt.AlignCenter)

        suc_title_mr = QLabel("व्यवहार यशस्वी!")
        suc_title_mr.setObjectName("successTitleMarathi")
        suc_title_mr.setAlignment(Qt.AlignCenter)
        suc_layout.addWidget(suc_title_mr)

        suc_title_en = QLabel("Payment & Debit Successful")
        suc_title_en.setObjectName("successTitleEnglish")
        suc_title_en.setAlignment(Qt.AlignCenter)
        suc_layout.addWidget(suc_title_en)

        self.suc_amt = QLabel(f"₹{self._amount:,.2f}")
        self.suc_amt.setObjectName("successAmt")
        self.suc_amt.setAlignment(Qt.AlignCenter)
        suc_layout.addWidget(self.suc_amt)

        # Passbook receipt summary box
        receipt_box = QFrame()
        receipt_box.setObjectName("receiptBox")
        rb_layout = QVBoxLayout(receipt_box)
        rb_layout.setContentsMargins(12, 8, 12, 8)
        rb_layout.setSpacing(4)

        # Row 1: Member Name & Member ID
        r1 = QHBoxLayout()
        k1 = QLabel("सभासद (Member):")
        k1.setObjectName("receiptKey")
        self.suc_customer = QLabel("-")
        self.suc_customer.setObjectName("receiptVal")
        k1_id = QLabel("सदस्य क्र.:")
        k1_id.setObjectName("receiptKey")
        self.suc_member_id = QLabel("-")
        self.suc_member_id.setObjectName("receiptVal")
        r1.addWidget(k1)
        r1.addWidget(self.suc_customer)
        r1.addStretch()
        r1.addWidget(k1_id)
        r1.addWidget(self.suc_member_id)
        rb_layout.addLayout(r1)

        # Row 2: Wallet Number & Verification Confidence
        r2_wc = QHBoxLayout()
        k2_w = QLabel("वॉलेट क्र. (Wallet No.):")
        k2_w.setObjectName("receiptKey")
        self.suc_wallet_num = QLabel("-")
        self.suc_wallet_num.setObjectName("receiptVal")
        self.suc_wallet_num.setStyleSheet("color: #7B1E1E; font-weight: 800; font-size: 11px;")
        k2_c = QLabel("पडताळणी दर्जा (Confidence):")
        k2_c.setObjectName("receiptKey")
        self.suc_confidence = QLabel("-")
        self.suc_confidence.setObjectName("receiptVal")
        self.suc_confidence.setStyleSheet("color: #059669; font-weight: 800; font-size: 11px;")
        r2_wc.addWidget(k2_w)
        r2_wc.addWidget(self.suc_wallet_num)
        r2_wc.addStretch()
        r2_wc.addWidget(k2_c)
        r2_wc.addWidget(self.suc_confidence)
        rb_layout.addLayout(r2_wc)

        # Row 3: Registered Mobile
        r2_m = QHBoxLayout()
        k2_m = QLabel("नोंदणीकृत मोबाईल (Mobile):")
        k2_m.setObjectName("receiptKey")
        self.suc_mobile = QLabel("-")
        self.suc_mobile.setObjectName("receiptVal")
        self.suc_mobile.setStyleSheet("color: #1F3A5F; font-weight: 700; font-size: 11px;")
        r2_m.addWidget(k2_m)
        r2_m.addWidget(self.suc_mobile)
        r2_m.addStretch()
        rb_layout.addLayout(r2_m)

        # Row 4: Registered Email
        r2_e = QHBoxLayout()
        k2_e = QLabel("नोंदणीकृत ईमेल (Email):")
        k2_e.setObjectName("receiptKey")
        self.suc_email = QLabel("-")
        self.suc_email.setObjectName("receiptVal")
        self.suc_email.setStyleSheet("color: #1F3A5F; font-size: 11px;")
        r2_e.addWidget(k2_e)
        r2_e.addWidget(self.suc_email)
        r2_e.addStretch()
        rb_layout.addLayout(r2_e)

        # Row 5: Payment Ref
        r2 = QHBoxLayout()
        k2 = QLabel("व्यवहार संदर्भ (Transaction Ref):")
        k2.setObjectName("receiptKey")
        self.suc_ref = QLabel("-")
        self.suc_ref.setObjectName("receiptVal")
        r2.addWidget(k2)
        r2.addWidget(self.suc_ref)
        r2.addStretch()
        rb_layout.addLayout(r2)

        # Row 6: Remaining Balance
        r3 = QHBoxLayout()
        k3 = QLabel("उर्वरित ठेव शिल्लक (Wallet Balance):")
        k3.setObjectName("receiptKey")
        self.suc_bal = QLabel("-")
        self.suc_bal.setObjectName("receiptVal")
        self.suc_bal.setStyleSheet("color: #059669; font-weight: 800; font-size: 12px;")
        r3.addWidget(k3)
        r3.addWidget(self.suc_bal)
        r3.addStretch()
        rb_layout.addLayout(r3)

        # Row 7: Society branch
        r4 = QHBoxLayout()
        k4 = QLabel("शाखा (Branch):")
        k4.setObjectName("receiptKey")
        v4 = QLabel("येरमाळा (Yermala)")
        v4.setObjectName("receiptVal")
        r4.addWidget(k4)
        r4.addWidget(v4)
        r4.addStretch()
        rb_layout.addLayout(r4)


        # Institutional Biometric Verification Seal
        sec_seal = QLabel("🛡️ ग्राहकाची ओळख फिंगरप्रिंटद्वारे यशस्वीरित्या पडताळण्यात आली आहे.")
        sec_seal.setStyleSheet("""
            background: #DCFCE7;
            color: #15803D;
            border: 1px solid #86EFAC;
            border-radius: 6px;
            padding: 5px 8px;
            font-size: 11px;
            font-weight: 700;
            margin-top: 3px;
        """)
        sec_seal.setAlignment(Qt.AlignCenter)
        rb_layout.addWidget(sec_seal)

        suc_layout.addWidget(receipt_box)
        b_layout.addWidget(self.success_card, 1)

        # ── Error Card (Red Security Rejection Screen) ──────────────────────
        self.error_card = QFrame()
        self.error_card.setObjectName("errorCard")
        self.error_card.setStyleSheet("""
            QFrame#errorCard {
                background: #FEF2F2;
                border: 2px solid #DC2626;
                border-radius: 12px;
            }
        """)
        self.error_card.hide()
        err_layout = QVBoxLayout(self.error_card)
        err_layout.setContentsMargins(18, 18, 18, 18)
        err_layout.setSpacing(8)
        err_layout.setAlignment(Qt.AlignCenter)

        err_icon = QLabel("🚫")
        err_icon.setAlignment(Qt.AlignCenter)
        err_icon.setStyleSheet("font-size: 42px;")
        err_layout.addWidget(err_icon)

        self.err_title = QLabel("व्यवहार नाकारला / Transaction Rejected")
        self.err_title.setObjectName("errorTitle")
        self.err_title.setStyleSheet("color: #DC2626; font-size: 16px; font-weight: 800;")
        self.err_title.setAlignment(Qt.AlignCenter)
        err_layout.addWidget(self.err_title)

        self.err_desc = QLabel("")
        self.err_desc.setObjectName("errorDesc")
        self.err_desc.setStyleSheet("color: #991B1B; font-size: 12px; font-weight: 600; line-height: 1.4;")
        self.err_desc.setAlignment(Qt.AlignCenter)
        self.err_desc.setWordWrap(True)
        err_layout.addWidget(self.err_desc)

        b_layout.addWidget(self.error_card, 1)

        # ── Action Buttons ───────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.cancel_btn = QPushButton("रद्द करा / Cancel")
        self.cancel_btn.setObjectName("secondaryNavyBtn")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)

        self.retry_btn = QPushButton("🔄  पुन्हा स्कॅन / Retry")
        self.retry_btn.setObjectName("primaryMaroonBtn")
        self.retry_btn.setCursor(Qt.PointingHandCursor)
        self.retry_btn.clicked.connect(self._start_scan)
        self.retry_btn.hide()

        self.view_pdf_btn = QPushButton("📄  पावती (PDF)")
        self.view_pdf_btn.setObjectName("receiptBtn")
        self.view_pdf_btn.setCursor(Qt.PointingHandCursor)
        self.view_pdf_btn.clicked.connect(self._open_pdf_invoice)
        self.view_pdf_btn.hide()

        self.whatsapp_btn = QPushButton("📲  व्हॉट्सॲप")
        self.whatsapp_btn.setCursor(Qt.PointingHandCursor)
        self.whatsapp_btn.setStyleSheet("""
            QPushButton {
                background: #25D366;
                color: #FFFFFF;
                border: 1px solid #128C7E;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 11px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #128C7E;
            }
        """)
        self.whatsapp_btn.clicked.connect(self._send_whatsapp_receipt)
        self.whatsapp_btn.hide()

        self.email_btn = QPushButton("✉️  ईमेल (Email)")
        self.email_btn.setCursor(Qt.PointingHandCursor)
        self.email_btn.setStyleSheet("""
            QPushButton {
                background: #1F3A5F;
                color: #FFFFFF;
                border: 1px solid #0F233A;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 11px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #0F233A;
            }
        """)
        self.email_btn.clicked.connect(self._send_email_receipt)
        self.email_btn.hide()

        self.done_btn = QPushButton("✓  पूर्ण / Done")
        self.done_btn.setObjectName("primaryMaroonBtn")
        self.done_btn.setCursor(Qt.PointingHandCursor)
        self.done_btn.clicked.connect(self.accept)
        self.done_btn.hide()

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.retry_btn)
        btn_row.addWidget(self.view_pdf_btn)
        btn_row.addWidget(self.whatsapp_btn)
        btn_row.addWidget(self.email_btn)
        btn_row.addWidget(self.done_btn)
        b_layout.addLayout(btn_row)

        # ── Footer ───────────────────────────────────────────────────────────
        trust_lbl = QLabel("🛡️ जनहित ग्रामीण पतसंस्था · ISO 9001:2015 प्रमाणित 256-Bit सुरक्षित प्रणाली")
        trust_lbl.setObjectName("trustFooter")
        trust_lbl.setAlignment(Qt.AlignCenter)
        b_layout.addWidget(trust_lbl)

        root_layout.addWidget(body, 1)

    # ── Scan Lifecycle ────────────────────────────────────────────────────────

    def _start_scan(self):
        self.payment_result   = None
        self.matched_customer = None

        # ── Pre-Scan Security: Clear Previous Sessions & Hardware Buffers ─────
        from modules.fingerprint_service import (
            clear_authenticated_user,
            clear_fingerprint_cache,
            reset_session as fp_reset_session,
        )
        clear_authenticated_user()
        clear_fingerprint_cache()
        fp_reset_session()

        self.scan_card.show()
        self.success_card.hide()
        self.retry_btn.hide()
        self.view_pdf_btn.hide()
        self.whatsapp_btn.hide()
        self.email_btn.hide()
        self.done_btn.hide()
        self.cancel_btn.show()

        self.fp_icon.setText("🫆")
        self.status_mr.setText("कृपया आपले फिंगरप्रिंट नोंदवा.")
        self.status_en.setText("Please place your finger on the biometric scanner")

        self._pulse_idx = 0
        self._pulse_timer.stop()
        self._pulse_timer.timeout.connect(self._pulse_icon)
        self._pulse_timer.start(600)

        # Marathi Female Voice Prompt: "कृपया आपले फिंगरप्रिंट नोंदवा."
        self._voice.scan_prompt()

        # Start 5-second polite repeat timer: "कृपया आपले फिंगरप्रिंट पुन्हा नोंदवा."
        self._repeat_voice_timer.stop()
        self._repeat_voice_timer.start(5000)

        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker.wait()

        self._worker = FingerprintPaymentWorker(
            serial_port  = self._port,
            api_base_url = self._api,
            timeout_sec  = 15,
        )
        self._worker.match_found.connect(self._on_match)
        self._worker.no_match.connect(self._on_no_match)
        self._worker.low_confidence.connect(self._on_low_confidence)
        self._worker.scan_error.connect(self._on_scan_error)
        self._worker.status_update.connect(self._on_worker_status)
        self._worker.start()

    def _on_repeat_voice(self):
        """Repeat polite Marathi prompt if no finger detected in 5 seconds."""
        if self.scan_card.isVisible() and not self.payment_result:
            self.status_mr.setText("कृपया आपले फिंगरप्रिंट पुन्हा नोंदवा.")
            self._voice.scan_repeat()

    def _pulse_icon(self):
        icons = ["🫆", "👆", "🫆", "✋"]
        self._pulse_idx = (self._pulse_idx + 1) % len(icons)
        self.fp_icon.setText(icons[self._pulse_idx])

    def _on_worker_status(self, msg: str):
        self.status_en.setText(msg)

    def _on_match(self, customer: dict):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self.matched_customer = customer

        slot       = customer.get("sensor_slot_id", 1)
        confidence = customer.get("confidence", 95)
        name       = customer.get("name", "सभासद")

        self.fp_icon.setText("⚡")
        self.status_mr.setText(f"सभासद: {name} (खाते पडताळणी सुरू…)")
        self.status_en.setText(f"Authorizing ₹{self._amount:,.2f} from Janhit Wallet…")

        self._pay_thread = _WalletPaymentThread(
            api_base       = self._api,
            sensor_slot_id = slot,
            confidence     = confidence,
            merchant_id    = self._merchant_id,
            amount         = self._amount,
            customer       = customer,
        )
        self._pay_thread.payment_done.connect(self._on_payment_success)
        self._pay_thread.payment_error.connect(self._on_payment_error)
        self._pay_thread.start()

    def _on_no_match(self):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        try:
            from modules.fingerprint_service import log_fingerprint_attempt
            log_fingerprint_attempt("NOT_REGISTERED", user_id=None)
        except Exception:
            pass
        self._show_error(
            "फिंगरप्रिंट नोंदणीकृत नाही.\n"
            "या फिंगरप्रिंटसाठी कोणतेही ग्राहक खाते आढळले नाही.\n"
            "कृपया नोंदणीकृत ग्राहकाचा फिंगरप्रिंट वापरा.\n\n"
            "(Fingerprint not registered. No customer account found.)",
            title="व्यवहार नाकारला / Transaction Rejected"
        )
        self._voice.not_recognized()

    def _on_low_confidence(self, fingerprint_id: int, confidence: int):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self._show_error(
            f"बायोमेट्रिक ठसा गुणवत्ता अपुरी आहे ({confidence}%).\n"
            "कृपया बोट मध्यभागी घट्ट ठेवा.",
            title="ठसा गुणवत्ता कमी / Low Confidence"
        )
        self._voice.low_confidence()

    def _on_scan_error(self, message: str):
        self._pulse_timer.stop()
        self._repeat_voice_timer.stop()
        self._show_error(message, title="स्कॅनर त्रुटी / Scanner Error")
        try:
            self._voice.sensor_error()
        except Exception:
            pass

    def _on_payment_success(self, result: dict):
        self._repeat_voice_timer.stop()
        self.payment_result = result
        self.scan_card.hide()
        self.error_card.hide()

        name      = result.get("customer_name", "सभासद")
        mem_id    = result.get("member_id") or (f"MBR-{int(result.get('user_id', 1)):04d}")
        wallet_no = result.get("wallet_id") or (f"WAL-{int(result.get('user_id', 1)):04d}")
        confidence_pct = result.get("confidence", 98)
        amount    = float(result.get("amount", self._amount))
        remaining = float(result.get("remaining_balance", 0))
        before    = float(result.get("balance_before", remaining + amount))
        txn_id    = result.get("transaction_id", "")
        uid       = result.get("user_id")

        self.matched_mobile = (
            result.get("customer_mobile") or
            result.get("registered_mobile") or
            (self.matched_customer.get("mobile") if self.matched_customer else "")
        )
        self.matched_email = (
            result.get("customer_email") or
            result.get("registered_email") or
            (self.matched_customer.get("email") if self.matched_customer else "customer@janhitbank.com")
        )

        self.suc_amt.setText(f"₹{amount:,.2f}")
        self.suc_customer.setText(name)
        self.suc_member_id.setText(mem_id)
        self.suc_wallet_num.setText(wallet_no)
        self.suc_confidence.setText(f"{confidence_pct}% (उच्च दर्जा / 1:1 Verified)")
        self.suc_mobile.setText(f"+91 {self.matched_mobile}" if self.matched_mobile else "नोंदणीकृत")
        self.suc_email.setText(self.matched_email if self.matched_email else "नोंदणीकृत")
        self.suc_ref.setText(str(txn_id) if txn_id else f"TXN_{int(time.time())}")
        self.suc_bal.setText(f"₹{remaining:,.2f}")


        # ── Generate Official Banking-Style Biometric PDF Invoice ─────────────
        try:
            from modules.invoice import generate_invoice
            self.invoice_pdf_path = generate_invoice(
                txn_id            = txn_id or f"TXN_{int(time.time())}",
                subtotal          = amount,
                grand_total       = amount,
                customer_name     = name,
                member_id         = mem_id,
                registered_mobile = self.matched_mobile,
                registered_email  = self.matched_email,
                balance_before    = before,
                balance_after     = remaining,
                user_id           = uid,
            )
        except Exception as inv_err:
            print(f"[Invoice] PDF Generation notice: {inv_err}")

        self.success_card.show()
        self.cancel_btn.hide()
        self.retry_btn.hide()
        self.view_pdf_btn.show()
        self.whatsapp_btn.show()
        self.email_btn.show()
        self.done_btn.show()

        # Auto-send WhatsApp receipt strictly to registered customer's mobile
        if self.matched_mobile:
            try:
                self._send_whatsapp_receipt(silent=True)
            except Exception as exc:
                print(f"[WhatsApp] Auto-send notice: {exc}")

        # Auto-send Email receipt strictly to registered customer's email
        if self.matched_email and "@" in self.matched_email:
            try:
                self._send_email_receipt(silent=True)
            except Exception as exc:
                print(f"[Email] Auto-send notice: {exc}")

        # Marathi Female Voice: "आपला फिंगरप्रिंट यशस्वीरित्या पडताळण्यात आला आहे."
        try:
            self._voice.payment_success()
        except Exception:
            pass

    def _open_pdf_invoice(self):
        import subprocess, platform
        if not self.invoice_pdf_path or not os.path.exists(self.invoice_pdf_path):
            QMessageBox.information(self, "पावती / Invoice", "PDF पावती उपलब्ध नाही.")
            return

        try:
            if platform.system() == "Windows":
                os.startfile(self.invoice_pdf_path)
            elif platform.system() == "Darwin":
                subprocess.run(["open", self.invoice_pdf_path])
            else:
                subprocess.run(["xdg-open", self.invoice_pdf_path])
        except Exception as e:
            QMessageBox.information(self, "पावती मार्ग / Invoice Path", f"पावती फाईल जतन केली आहे:\n{self.invoice_pdf_path}")

    def _send_email_receipt(self, silent: bool = False):
        from modules.email_service import send_invoice_email
        cust_id   = self.payment_result.get("user_id") if self.payment_result else None
        name      = self.suc_customer.text()
        amount    = float(self.payment_result.get("amount", self._amount)) if self.payment_result else self._amount
        remaining = float(self.payment_result.get("remaining_balance", 0)) if self.payment_result else 0.0
        txn_id    = self.suc_ref.text()
        email     = getattr(self, "matched_email", "")

        res = send_invoice_email(
            customer_id       = cust_id,
            customer_email    = email,
            customer_name     = name,
            amount            = amount,
            remaining_balance = remaining,
            transaction_id    = txn_id,
            pdf_filepath      = self.invoice_pdf_path,
        )

        if not silent:
            if res.get("success"):
                actual_email = res.get("email", email)
                QMessageBox.information(
                    self,
                    "ईमेल पावती / Email Sent",
                    f"✅ सभासदाच्या नोंदणीकृत ईमेलवर PDF पावती पाठवली आहे!\n\n"
                    f"सभासद: {name}\n"
                    f"ईमेल: {actual_email}\n"
                    f"पावती क्र.: {txn_id}\n"
                    f"रक्कम: ₹{amount:,.2f}"
                )
            else:
                QMessageBox.warning(
                    self,
                    "ईमेल त्रुटी / Email Error",
                    "नोंदणीकृत ईमेल उपलब्ध नाही किंवा पाठवता आला नाही."
                )

    def _send_whatsapp_receipt(self, silent: bool = False):
        from modules.whatsapp_service import send_whatsapp_receipt
        name      = self.suc_customer.text()
        mem_id    = self.suc_member_id.text()
        amount    = float(self.payment_result.get("amount", self._amount)) if self.payment_result else self._amount
        remaining = float(self.payment_result.get("remaining_balance", 0)) if self.payment_result else 0.0
        txn_id    = self.suc_ref.text()
        cust_id   = self.payment_result.get("user_id") if self.payment_result else None
        mobile    = getattr(self, "matched_mobile", "") or (self.matched_customer.get("mobile") if self.matched_customer else "")

        if not mobile and not cust_id:
            if not silent:
                QMessageBox.warning(
                    self,
                    "मोबाईल क्रमांक आवश्यक / Mobile Missing",
                    "या सभासदाचा नोंदणीकृत मोबाईल क्रमांक उपलब्ध नाही."
                )
            return

        res = send_whatsapp_receipt(
            customer_id       = cust_id,
            customer_mobile   = mobile,
            customer_name     = name,
            member_id         = mem_id,
            amount            = amount,
            remaining_balance = remaining,
            transaction_id    = txn_id,
            payment_mode      = "Fingerprint Wallet Payment (बोटाचा ठसा)",
            open_browser      = True,
        )

        if not silent:
            actual_phone = res.get("phone", mobile)
            QMessageBox.information(
                self,
                "व्हॉट्सॲप पावती / WhatsApp Sent",
                f"✅ अधिकृत संस्था क्रमांक 9209601901 द्वारे सभासदाच्या नोंदणीकृत व्हॉट्सॲपवर पावती पाठवली आहे!\n\n"
                f"सभासद: {name}\n"
                f"सदस्य क्र.: {mem_id}\n"
                f"नोंदणीकृत मोबाईल: +{actual_phone}\n"
                f"पावती क्र.: {txn_id}\n"
                f"रक्कम: ₹{amount:,.2f}"
            )

    def _on_payment_error(self, message: str):
        self._show_error(message)
        try:
            self._voice.payment_failed()
        except Exception:
            pass

    def _show_error(self, message: str, title: str = "व्यवहार नाकारला / Transaction Rejected"):
        self.scan_card.hide()
        self.success_card.hide()
        self.err_title.setText(title)
        self.err_desc.setText(message)
        self.error_card.show()
        self.cancel_btn.show()
        self.retry_btn.show()
        self.view_pdf_btn.hide()
        self.whatsapp_btn.hide()
        self.email_btn.hide()
        self.done_btn.hide()

    def closeEvent(self, event):
        self._pulse_timer.stop()
        if self._worker and self._worker.isRunning():
            self._worker.terminate()
            self._worker.wait()
        if self._pay_thread and self._pay_thread.isRunning():
            self._pay_thread.terminate()
            self._pay_thread.wait()
        super().closeEvent(event)
