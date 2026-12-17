"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Official Cooperative Banking Authentication & Employee Login Portal
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QSizePolicy, QGraphicsDropShadowEffect
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QColor


class LoginScreen(QWidget):
    login_success = pyqtSignal(dict)   # emits user dict on success

    def __init__(self, auth_callback):
        super().__init__()
        self.auth_callback = auth_callback
        self._build_ui()

    def _build_ui(self):
        self.setObjectName("loginScreen")
        self.setStyleSheet("""
            QWidget#loginScreen {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #5E1414, stop:0.4 #7B1E1E, stop:1 #1F3A5F);
            }
        """)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Left Institutional Branding Panel ─────────────────────────────────
        left = QWidget()
        left.setFixedWidth(490)
        left.setStyleSheet("background: transparent;")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(44, 40, 44, 40)
        lv.addStretch(1)

        # Emblem & Society Header
        logo_lbl = QLabel("🏛️")
        logo_lbl.setAlignment(Qt.AlignCenter)
        logo_lbl.setStyleSheet("""
            font-size: 54px;
            background: rgba(255, 255, 255, 0.12);
            border: 3px solid #D4AF37;
            border-radius: 40px;
            min-width: 80px; max-width: 80px; min-height: 80px; max-height: 80px;
        """)

        brand_mr = QLabel("जनहित ग्रामीण बिगरशेती\nसहकारी पतसंस्था मर्या. येरमाळा")
        brand_mr.setAlignment(Qt.AlignCenter)
        brand_mr.setStyleSheet("""
            font-family: 'Noto Sans Devanagari', 'Mukta', sans-serif;
            font-size: 21px;
            font-weight: 800;
            color: #FFFFFF;
            line-height: 1.3;
            letter-spacing: 0.5px;
        """)

        brand_en = QLabel("Janhit Rural Non-Agricultural Co-op Credit Society Ltd., Yermala")
        brand_en.setAlignment(Qt.AlignCenter)
        brand_en.setStyleSheet("""
            font-size: 11px;
            font-weight: 600;
            color: #F6E6B4;
            letter-spacing: 0.3px;
        """)

        motto_lbl = QLabel("॥ सहकार • स्वाभिमान • स्वावलंबन ॥")
        motto_lbl.setAlignment(Qt.AlignCenter)
        motto_lbl.setStyleSheet("""
            font-size: 12px;
            font-weight: 800;
            color: #FFDF73;
            background: rgba(0, 0, 0, 0.3);
            border-radius: 12px;
            border: 1px solid rgba(212, 175, 55, 0.5);
            padding: 4px 14px;
        """)

        sys_title = QLabel("बायोमेट्रिक डिजिटल बँकिंग व पेमेंट प्रणाली\nBiometric Digital Banking & POS System")
        sys_title.setAlignment(Qt.AlignCenter)
        sys_title.setStyleSheet("font-size: 13px; font-weight: 600; color: #E2E8F0; line-height: 1.4;")

        lv.addWidget(logo_lbl, alignment=Qt.AlignCenter)
        lv.addSpacing(10)
        lv.addWidget(brand_mr)
        lv.addWidget(brand_en)
        lv.addSpacing(8)
        lv.addWidget(motto_lbl, alignment=Qt.AlignCenter)
        lv.addSpacing(12)
        lv.addWidget(sys_title)
        lv.addSpacing(16)

        # Trust Badges
        for feat in [
            "🛡️  ISO 9001:2015 प्रमाणित पतसंस्था",
            "🫆  सुरक्षित बायोमेट्रिक बोटाचा ठसा पडताळणी",
            "💼  सदस्य ठेव वॉलेट व दैनिक व्यवहार प्रणाली",
            "📍  शाखा: येरमाळा, ता. कळंब, जि. धाराशिव"
        ]:
            pill = QLabel(feat)
            pill.setStyleSheet("""
                background: rgba(255, 255, 255, 0.09);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 12px;
                font-weight: 600;
                margin: 2px 10px;
            """)
            lv.addWidget(pill)

        lv.addStretch(1)

        # ── Right Login Card ──────────────────────────────────────────────────
        right = QWidget()
        right.setStyleSheet("background: transparent;")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(30, 0, 50, 0)
        rv.addStretch(1)

        card = QFrame()
        card.setObjectName("loginCard")
        card.setFixedWidth(410)
        card.setStyleSheet("""
            QFrame#loginCard {
                background: #FFFFFF;
                border-radius: 16px;
                border: 2px solid #E2D8C0;
            }
        """)
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(35)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 110))
        card.setGraphicsEffect(shadow)

        cv = QVBoxLayout(card)
        cv.setContentsMargins(34, 32, 34, 32)
        cv.setSpacing(14)

        card_badge = QLabel("कर्मचारी प्रवेशद्वार / Official Banking Portal")
        card_badge.setStyleSheet("""
            color: #7B1E1E;
            font-size: 11px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        """)

        title = QLabel("साइन इन करा / Sign In")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #1F3A5F;")

        subtitle = QLabel("जनहित पतसंस्था प्रणालीमध्ये लॉग इन करा")
        subtitle.setStyleSheet("font-size: 12px; color: #64748B;")

        cv.addWidget(card_badge)
        cv.addWidget(title)
        cv.addWidget(subtitle)

        # Divider
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background: #E2D8C0;")
        sep.setFixedHeight(1)
        cv.addWidget(sep)

        # Username
        u_lbl = QLabel("वापरकर्ता नाव / Username")
        u_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #1F3A5F;")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("उदा. admin किंवा cashier")
        self.username_input.setFixedHeight(42)
        self.username_input.setStyleSheet("""
            QLineEdit {
                background: #FAF6EB;
                border: 1.5px solid #CBD5E1;
                border-radius: 8px;
                padding: 0 12px;
                font-size: 13px;
                color: #1F3A5F;
            }
            QLineEdit:focus { border: 1.5px solid #7B1E1E; background: #FFFFFF; }
        """)

        # Password
        p_lbl = QLabel("पासवर्ड / Password")
        p_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #1F3A5F;")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("पासवर्ड प्रविष्ट करा")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setFixedHeight(42)
        self.password_input.setStyleSheet("""
            QLineEdit {
                background: #FAF6EB;
                border: 1.5px solid #CBD5E1;
                border-radius: 8px;
                padding: 0 12px;
                font-size: 13px;
                color: #1F3A5F;
            }
            QLineEdit:focus { border: 1.5px solid #7B1E1E; background: #FFFFFF; }
        """)

        # Error label
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("""
            color: #DC2626;
            background: #FEF2F2;
            border: 1px solid #FECACA;
            border-radius: 6px;
            padding: 8px 10px;
            font-size: 12px;
            font-weight: 600;
        """)
        self.error_label.hide()

        # Login button
        self.login_btn = QPushButton("सुरक्षित लॉगिन करा / Secure Login →")
        self.login_btn.setFixedHeight(46)
        self.login_btn.setCursor(Qt.PointingHandCursor)
        self.login_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 #7B1E1E, stop:1 #9E2A2B);
                color: #FFFFFF;
                border: 1px solid #5E1414;
                border-radius: 8px;
                font-size: 14px;
                font-weight: 800;
                letter-spacing: 0.3px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 #5E1414, stop:1 #7B1E1E);
            }
        """)
        self.login_btn.clicked.connect(self._do_login)

        demo_lbl = QLabel("डेमो लॉगिन: admin/admin123  ·  cashier/cashier123")
        demo_lbl.setAlignment(Qt.AlignCenter)
        demo_lbl.setStyleSheet("font-size: 11px; color: #64748B; font-weight: 600;")

        cv.addWidget(u_lbl)
        cv.addWidget(self.username_input)
        cv.addWidget(p_lbl)
        cv.addWidget(self.password_input)
        cv.addWidget(self.error_label)
        cv.addWidget(self.login_btn)
        cv.addWidget(demo_lbl)

        rv.addWidget(card, alignment=Qt.AlignCenter)
        rv.addStretch(1)

        outer.addWidget(left)
        outer.addWidget(right, 1)

        # Enter key shortcut
        self.password_input.returnPressed.connect(self._do_login)
        self.username_input.returnPressed.connect(self._do_login)

    def _do_login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:
            self._show_error("कृपया वापरकर्ता नाव आणि पासवर्ड प्रविष्ट करा.")
            return

        user = self.auth_callback(username, password)
        if user:
            self.error_label.hide()
            self.login_success.emit(user)
        else:
            self._show_error("अवैध वापरकर्ता नाव किंवा पासवर्ड.")
            self.password_input.clear()

    def _show_error(self, msg: str):
        self.error_label.setText(f"⚠️  {msg}")
        self.error_label.show()
