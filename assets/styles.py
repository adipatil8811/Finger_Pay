"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Global Normalized Design System & Institutional Banking Stylesheet
Strict 8px / 16px / 24px / 32px Spacing Rhythm & Typography Hierarchy
"""

STYLESHEET = """
/* ── Global Base ──────────────────────────────────────────────────────────── */
* {
    font-family: 'Segoe UI', 'Noto Sans Devanagari', 'Nirmala UI', Arial, sans-serif;
    font-size: 13.5px;
    color: #1E293B;
}

QMainWindow, QWidget#centralWidget, QDialog {
    background-color: #FAF8F5;
}

/* ── 1. Institutional Top Header (Normalized 78px height) ────────────────── */
QWidget#institutionalHeader {
    background-color: #7B1E1E;
    border-bottom: 2.5px solid #D4AF37;
    min-height: 78px;
    max-height: 78px;
}

QLabel#orgNameMarathi {
    font-size: 16.5px;
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: 0.3px;
}

QLabel#orgNameEnglish {
    font-size: 11px;
    font-weight: 600;
    color: #F6E6B4;
    letter-spacing: 0.2px;
}

QLabel#orgMotto {
    font-size: 11px;
    font-weight: 700;
    color: #FFDF73;
    padding: 2px 10px;
    background: rgba(0, 0, 0, 0.28);
    border-radius: 8px;
    border: 1px solid rgba(212, 175, 55, 0.5);
}

QLabel#orgContactInfo {
    font-size: 11.5px;
    font-weight: 600;
    color: #FFFFFF;
}

QWidget#complianceStrip {
    background-color: #1F3A5F;
    border-bottom: 1px solid #132742;
    min-height: 26px;
    max-height: 26px;
}

QLabel#complianceText {
    font-size: 11.5px;
    font-weight: 600;
    color: #E2E8F0;
}

/* ── 2. Sidebar Navigation (Normalized 46px item height) ─────────────────── */
QWidget#sidebar {
    background-color: #F5EFE0;
    border-right: 1px solid #E2D8C0;
}

QLabel#sidebarHeader {
    font-size: 11px;
    font-weight: 800;
    color: #7B1E1E;
    text-transform: uppercase;
    letter-spacing: 1px;
    padding: 8px 12px 4px 12px;
}

QPushButton#sidebarBtn {
    background-color: transparent;
    color: #334155;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 700;
    margin: 2px 8px;
    min-height: 46px;
    max-height: 46px;
}

QPushButton#sidebarBtn:hover {
    background-color: rgba(123, 30, 30, 0.08);
    color: #7B1E1E;
}

QPushButton#sidebarBtn:checked {
    background-color: #7B1E1E;
    color: #FFFFFF;
    font-weight: 800;
    border-left: 4px solid #D4AF37;
}

/* ── 3. Page Sub-Header (Normalized 48px height) ─────────────────────────── */
QWidget#header {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2D8C0;
    min-height: 48px;
    max-height: 48px;
}

QLabel#headerTitle {
    font-size: 18px;
    font-weight: 800;
    color: #7B1E1E;
}

QLabel#pageTitle {
    font-size: 22px;
    font-weight: 800;
    color: #7B1E1E;
}

QLabel.sectionTitle, QLabel#sectionTitle {
    font-size: 17px;
    font-weight: 700;
    color: #1F3A5F;
}

QLabel.cardTitle, QLabel#cardTitle, QLabel#summaryTitle {
    font-size: 15px;
    font-weight: 700;
    color: #7B1E1E;
}

QLabel.summaryAmount, QLabel#summaryAmount {
    font-size: 15px;
    font-weight: 700;
    color: #1F3A5F;
}

QLabel#headerInfo {
    font-size: 12.5px;
    font-weight: 700;
    color: #1F3A5F;
}

/* ── 4. Normalized Cards & Panels (12px radius, crisp borders) ──────────── */
QWidget#card, QFrame#card {
    background-color: #FFFFFF;
    border-radius: 12px;
    border: 1px solid #E2D8C0;
}

QFrame#goldCard {
    background-color: #FFFDF8;
    border-radius: 12px;
    border: 1.5px solid #D4AF37;
}

QFrame#navyCard {
    background-color: #1F3A5F;
    border-radius: 12px;
    border: 1px solid #132742;
}

QFrame#maroonCard {
    background-color: #7B1E1E;
    border-radius: 12px;
    border: 1px solid #5E1414;
}

/* ── 5. Standardized Button System (40-42px standard, 48-52px primary action) ─ */
QPushButton#primaryBtn, QPushButton#primaryMaroonBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #7B1E1E, stop:1 #9E2A2B);
    color: #FFFFFF;
    border: 1px solid #5E1414;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
    min-height: 24px;
}

QPushButton#primaryBtn:hover, QPushButton#primaryMaroonBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #5E1414, stop:1 #7B1E1E);
}

QPushButton#primaryBtn:disabled, QPushButton#primaryMaroonBtn:disabled {
    background: #CBD5E1;
    color: #94A3B8;
    border: 1px solid #94A3B8;
}

QPushButton#secondaryBtn, QPushButton#secondaryNavyBtn {
    background-color: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
    min-height: 24px;
}

QPushButton#secondaryBtn:hover, QPushButton#secondaryNavyBtn:hover {
    background-color: #F8FAFC;
    border-color: #1F3A5F;
    color: #1F3A5F;
}

QPushButton#navyBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #1F3A5F, stop:1 #2D548A);
    color: #FFFFFF;
    border: 1px solid #132742;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
    min-height: 24px;
}

QPushButton#navyBtn:hover {
    background-color: #132742;
}

QPushButton#successBtn {
    background-color: #059669;
    color: #FFFFFF;
    border: 1px solid #047857;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
    min-height: 24px;
}

QPushButton#successBtn:hover {
    background-color: #047857;
}

QPushButton#dangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #B91C1C;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
    min-height: 24px;
}

QPushButton#dangerBtn:hover {
    background-color: #B91C1C;
}

QPushButton#paymentBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #7B1E1E, stop:1 #5E1414);
    color: #FFFFFF;
    border: 2px solid #D4AF37;
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 13.5px;
    font-weight: 800;
    min-height: 32px;
}

QPushButton#paymentBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #9E2A2B, stop:1 #7B1E1E);
}

/* ── 6. Form Inputs (Normalized 42px height, 8px radius) ─────────────────── */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background-color: #FFFFFF;
    color: #1F3A5F;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 13px;
    min-height: 24px;
    selection-background-color: #7B1E1E;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border: 2px solid #7B1E1E;
    background-color: #FFFDF9;
}

QComboBox::drop-down {
    border: none;
    padding-right: 8px;
}

/* ── 7. Normalized Tables & Passbooks ────────────────────────────────────── */
QTableWidget, QTableView {
    background-color: #FFFFFF;
    alternate-background-color: #FAF8F5;
    border: 1px solid #E2D8C0;
    border-radius: 10px;
    gridline-color: #EDE4D0;
    selection-background-color: #7B1E1E;
    selection-color: #FFFFFF;
    font-size: 12.5px;
}

QTableWidget::item {
    padding: 6px 10px;
    border-bottom: 1px solid #EDE4D0;
}

QTableWidget::item:selected {
    background-color: #7B1E1E;
    color: #FFFFFF;
}

QHeaderView::section {
    background-color: #1F3A5F;
    color: #FFFFFF;
    font-weight: 700;
    font-size: 12px;
    padding: 8px 10px;
    border: none;
    border-right: 1px solid #2D548A;
    min-height: 24px;
}

/* ── 8. Tab Widgets ──────────────────────────────────────────────────────── */
QTabWidget::pane {
    border: 1px solid #E2D8C0;
    background-color: #FFFFFF;
    border-radius: 10px;
    top: -1px;
}

QTabBar::tab {
    background-color: #EFE8D6;
    color: #4A5568;
    padding: 8px 18px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 700;
    font-size: 12px;
    margin-right: 4px;
    border: 1px solid #E2D8C0;
    border-bottom: none;
}

QTabBar::tab:selected {
    background-color: #7B1E1E;
    color: #FFFFFF;
    border: 1px solid #7B1E1E;
}

QTabBar::tab:hover:!selected {
    background-color: #E4DBC5;
    color: #7B1E1E;
}

/* ── 9. Status Badges ────────────────────────────────────────────────────── */
QLabel#badgeAdmin {
    background-color: #7B1E1E;
    color: #FFFFFF;
    font-size: 10px;
    font-weight: 800;
    padding: 4px 10px;
    border-radius: 8px;
    border: 1px solid #D4AF37;
}

QLabel#badgeCashier {
    background-color: #1F3A5F;
    color: #FFFFFF;
    font-size: 10px;
    font-weight: 800;
    padding: 4px 10px;
    border-radius: 8px;
    border: 1px solid #38BDF8;
}

QLabel#badgeVerified {
    background-color: #DCFCE7;
    color: #15803D;
    font-size: 11px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid #86EFAC;
}

/* ── 10. Scrollbars ──────────────────────────────────────────────────────── */
QScrollBar:vertical {
    background: #FAF8F5;
    width: 8px;
    margin: 0;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #7B1E1E;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

/* ── 11. Footer / Status Bar (Normalized 28px height) ────────────────────── */
QStatusBar {
    background-color: #1F3A5F;
    color: #E2E8F0;
    font-size: 11px;
    font-weight: 600;
    border-top: 1px solid #132742;
    min-height: 28px;
}

QStatusBar::item {
    border: none;
}
"""

