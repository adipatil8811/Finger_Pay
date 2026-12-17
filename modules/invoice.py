"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Official Cooperative Society Banking & Biometric Transaction Receipt Generator
"""

import os
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph,
    Spacer, HRFlowable
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT

INVOICES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "invoices")


def generate_invoice(
    txn_id,
    items: list = None,
    subtotal: float = 0.0,
    total_gst: float = 0.0,
    grand_total: float = 0.0,
    payment_method: str = "Fingerprint Wallet Payment",
    cashier: str = "Counter Cashier",
    customer_name: str = "",
    member_id: str = "",
    registered_mobile: str = "",
    registered_email: str = "",
    balance_before: float = None,
    balance_after: float = None,
    user_id: int = None,
    merchant_name: str = "Yermala Branch Store (जनहित पतसंस्था)",
    merchant_id: str = "MERCH-001",
) -> str:
    """
    Generate an official Janhit Cooperative Credit Society Biometric Payment Receipt.
    Enforces fingerprint-bound identity display for payer, auditability, and banking compliance.
    """
    os.makedirs(INVOICES_DIR, exist_ok=True)
    now = datetime.now()
    safe_txn = f"{txn_id:05d}" if isinstance(txn_id, int) else str(txn_id)
    filename = f"INV-{safe_txn}-{now.strftime('%Y%m%d%H%M%S')}.pdf"
    filepath = os.path.join(INVOICES_DIR, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=14*mm,
        leftMargin=14*mm,
        topMargin=12*mm,
        bottomMargin=12*mm,
    )

    story = []

    # ── Institutional Header Styles ───────────────────────────────────────────
    org_mr_style = ParagraphStyle(
        "orgMr", fontSize=15, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"), spaceAfter=2
    )
    org_en_style = ParagraphStyle(
        "orgEn", fontSize=10, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#1F3A5F"), spaceAfter=2
    )
    tagline_style = ParagraphStyle(
        "tagline", fontSize=9, fontName="Helvetica-Oblique",
        alignment=TA_CENTER, textColor=colors.HexColor("#C96A1B"), spaceAfter=3
    )
    branch_style = ParagraphStyle(
        "branch", fontSize=8, fontName="Helvetica",
        alignment=TA_CENTER, textColor=colors.HexColor("#555555"), spaceAfter=6
    )
    doc_title_style = ParagraphStyle(
        "docTitle", fontSize=13, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"), spaceAfter=8
    )
    section_hdr_style = ParagraphStyle(
        "secHdr", fontSize=10, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1F3A5F"), spaceAfter=4
    )
    label_style = ParagraphStyle(
        "label", fontSize=8.5, fontName="Helvetica",
        textColor=colors.HexColor("#4A5568")
    )
    value_style = ParagraphStyle(
        "value", fontSize=8.5, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#1F3A5F")
    )
    auth_val_style = ParagraphStyle(
        "authVal", fontSize=8.5, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#15803D")
    )
    footer_style = ParagraphStyle(
        "footer", fontSize=8, fontName="Helvetica",
        alignment=TA_CENTER, textColor=colors.HexColor("#64748B"), spaceAfter=2
    )

    # ── Society Header ────────────────────────────────────────────────────────
    story.append(Paragraph("JANHIT RURAL NON-AGRICULTURAL CO-OP CREDIT SOCIETY LTD., YERMALA", org_mr_style))
    story.append(Paragraph("Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala", org_en_style))
    story.append(Paragraph("॥ Sahakar · Swabhiman · Swavalamban ॥", tagline_style))
    story.append(Paragraph("Reg No: OMD/KLB/RBN/1024 · ISO 9001:2015 Certified · Main Branch: Yermala, Dist. Dharashiv", branch_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#7B1E1E")))
    story.append(Spacer(1, 4))
    story.append(Paragraph("BIOMETRIC PAYMENT RECEIPT", doc_title_style))

    # ── 1. Invoice & Merchant Meta Table ───────────────────────────────────────
    meta_data = [
        [Paragraph("Transaction ID:", label_style), Paragraph(f"TXN-{safe_txn}", value_style),
         Paragraph("Date & Time:", label_style), Paragraph(now.strftime("%d %b %Y, %I:%M %p"), value_style)],
        [Paragraph("Invoice Number:", label_style), Paragraph(f"INV-{safe_txn}", value_style),
         Paragraph("Merchant Name:", label_style), Paragraph(merchant_name, value_style)],
        [Paragraph("Authorized Cashier:", label_style), Paragraph(cashier or "Officer", value_style),
         Paragraph("Merchant ID:", label_style), Paragraph(merchant_id, value_style)],
    ]
    meta_table = Table(meta_data, colWidths=[32*mm, 58*mm, 28*mm, 64*mm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAF6EB")),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#E2D8C0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 8))

    # ── 2. Payer Details (Biometrically Bound) ─────────────────────────────────
    story.append(Paragraph("PAYER DETAILS (BIOMETRIC IDENTITY)", section_hdr_style))
    payer_name  = customer_name or "Verified Member"
    mem_code    = member_id or (f"MEM-{user_id:04d}" if user_id else "MEM-0001")
    payer_phone = f"+91 {registered_mobile}" if registered_mobile else "Verified in Database"
    payer_email = registered_email or "Verified in Database"

    payer_data = [
        [Paragraph("Customer Name:", label_style), Paragraph(payer_name, value_style),
         Paragraph("Registered Mobile:", label_style), Paragraph(payer_phone, value_style)],
        [Paragraph("Member ID:", label_style), Paragraph(mem_code, value_style),
         Paragraph("Registered Email:", label_style), Paragraph(payer_email, value_style)],
    ]
    payer_table = Table(payer_data, colWidths=[32*mm, 58*mm, 30*mm, 62*mm])
    payer_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFFFF")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#1F3A5F")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(payer_table)
    story.append(Spacer(1, 8))

    # ── 3. Items Table (if cart items exist) ──────────────────────────────────
    if items:
        header = ["#", "Item Description", "Qty", "Rate (Rs.)", "GST%", "GST Amt", "Total (Rs.)"]
        col_widths = [10*mm, 62*mm, 15*mm, 24*mm, 18*mm, 24*mm, 29*mm]
        table_data = [header]
        for i, item in enumerate(items, 1):
            gst_amt = item["price"] * item["qty"] * item["gst"] / 100
            row_total = item["price"] * item["qty"] + gst_amt
            table_data.append([
                str(i),
                item["name"][:35],
                str(item["qty"]),
                f"{item['price']:.2f}",
                f"{item['gst']:.0f}%",
                f"{gst_amt:.2f}",
                f"{row_total:.2f}",
            ])

        items_table = Table(table_data, colWidths=col_widths)
        items_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7B1E1E")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAF6EB")]),
            ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 1), (0, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ]))
        story.append(items_table)
        story.append(Spacer(1, 6))

    # ── 4. Payment & Wallet Reconciliation Details ────────────────────────────
    story.append(Paragraph("PAYMENT & WALLET DETAILS", section_hdr_style))
    b_before_str = f"Rs. {balance_before:,.2f}" if balance_before is not None else "—"
    b_after_str  = f"Rs. {balance_after:,.2f}" if balance_after is not None else "—"

    pay_details = [
        [Paragraph("Amount Paid:", label_style), Paragraph(f"Rs. {grand_total:,.2f}", value_style),
         Paragraph("Payment Method:", label_style), Paragraph(payment_method, value_style)],
        [Paragraph("Wallet Balance Before:", label_style), Paragraph(b_before_str, value_style),
         Paragraph("Wallet Balance After:", label_style), Paragraph(b_after_str, value_style)],
        [Paragraph("Payment Status:", label_style), Paragraph("SUCCESSFUL (Yashaswi)", auth_val_style),
         Paragraph("Branch Currency:", label_style), Paragraph("INR (Indian Rupee)", value_style)],
    ]
    pay_table = Table(pay_details, colWidths=[38*mm, 52*mm, 36*mm, 56*mm])
    pay_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0FFF4")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#15803D")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#86EFAC")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(pay_table)
    story.append(Spacer(1, 8))

    # ── 5. Biometric Authentication Audit Card ────────────────────────────────
    uid_str = f"UID-{user_id}" if user_id else f"MBR-{safe_txn}"
    auth_data = [
        [Paragraph("Biometric Security Status:", label_style), Paragraph("✓ FINGERPRINT VERIFIED & AUTHENTICATED", auth_val_style),
         Paragraph("Authorized User ID:", label_style), Paragraph(uid_str, value_style)],
        [Paragraph("Identity Verification:", label_style), Paragraph("1:N Optical Sensor Match (256-bit Template)", value_style),
         Paragraph("Notification Dispatch:", label_style), Paragraph("Registered Mobile & Email Only", auth_val_style)],
    ]
    auth_table = Table(auth_data, colWidths=[38*mm, 58*mm, 34*mm, 52*mm])
    auth_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFDF7")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#D4AF37")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(auth_table)
    story.append(Spacer(1, 10))

    # ── 6. Official Footer ────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#7B1E1E")))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "This transaction was authorized through biometric fingerprint authentication.",
        ParagraphStyle("authNotice", fontSize=8.5, fontName="Helvetica-Bold", alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"))
    ))
    story.append(Paragraph("Official Transaction Receipt · Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala", footer_style))
    story.append(Paragraph("Official Support: +91 9209601901 · Email: janhitpatsanstha@gmail.com · © 2026", footer_style))

    doc.build(story)
    return filepath


def generate_transfer_receipt(
    txn_id: str,
    customer_name: str,
    member_id: str,
    savings_account_no: str,
    wallet_id: str,
    amount: float,
    savings_before: float = None,
    savings_after: float = None,
    wallet_before: float = None,
    wallet_after: float = None,
    registered_mobile: str = "",
    branch: str = "मुख्य शाखा: येरमाळा (Yermala)",
) -> str:
    """
    Generate an official Janhit Savings to FingerPay Wallet Biometric Transfer Receipt PDF.
    """
    os.makedirs(INVOICES_DIR, exist_ok=True)
    now = datetime.now()
    safe_txn = f"{txn_id}" if txn_id else f"TRF-{now.strftime('%Y%m%d%H%M%S')}"
    safe_clean_txn = "".join(c for c in safe_txn if c.isalnum() or c in "-_")
    filename = f"TRF-{safe_clean_txn}-{now.strftime('%Y%m%d%H%M%S')}.pdf"
    filepath = os.path.join(INVOICES_DIR, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=14*mm,
        leftMargin=14*mm,
        topMargin=12*mm,
        bottomMargin=12*mm,
    )

    story = []

    # ── Styles ──
    org_mr_style = ParagraphStyle(
        "orgMrTrf", fontSize=14, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"), spaceAfter=2
    )
    org_en_style = ParagraphStyle(
        "orgEnTrf", fontSize=10, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#1F3A5F"), spaceAfter=2
    )
    tagline_style = ParagraphStyle(
        "taglineTrf", fontSize=9, fontName="Helvetica-Oblique",
        alignment=TA_CENTER, textColor=colors.HexColor("#C96A1B"), spaceAfter=3
    )
    branch_style = ParagraphStyle(
        "branchTrf", fontSize=8, fontName="Helvetica",
        alignment=TA_CENTER, textColor=colors.HexColor("#555555"), spaceAfter=6
    )
    doc_title_style = ParagraphStyle(
        "docTitleTrf", fontSize=12, fontName="Helvetica-Bold",
        alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"), spaceAfter=8
    )
    label_style = ParagraphStyle("labelTrf", fontSize=8.5, fontName="Helvetica", textColor=colors.HexColor("#4A5568"))
    value_style = ParagraphStyle("valueTrf", fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.HexColor("#1F3A5F"))
    auth_val_style = ParagraphStyle("authValTrf", fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.HexColor("#15803D"))
    debit_style = ParagraphStyle("debitValTrf", fontSize=8.5, fontName="Helvetica-Bold", textColor=colors.HexColor("#7B1E1E"))
    footer_style = ParagraphStyle("footerTrf", fontSize=8, fontName="Helvetica", alignment=TA_CENTER, textColor=colors.HexColor("#718096"), spaceAfter=2)

    # ── 1. Header ──
    story.append(Paragraph("जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा", org_mr_style))
    story.append(Paragraph("Janhit Rural Non-Agricultural Co-op Credit Society Ltd., Yermala", org_en_style))
    story.append(Paragraph("॥ सहकार • स्वाभिमान • स्वावलंबन ॥", tagline_style))
    story.append(Paragraph(f"शाखा: {branch} · Reg No: OMD/KLB/RBN/1024", branch_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#7B1E1E"), spaceAfter=6))
    story.append(Paragraph("SAVINGS ACCOUNT TO FINGERPAY WALLET TRANSFER RECEIPT", doc_title_style))

    # ── 2. Member & Transaction Details Table ──
    date_str = now.strftime("%d %b %Y, %I:%M %p")
    meta_data = [
        [Paragraph("Transaction Reference ID:", label_style), Paragraph(str(txn_id), value_style),
         Paragraph("Date & Time:", label_style), Paragraph(date_str, value_style)],
        [Paragraph("Customer Name:", label_style), Paragraph(customer_name, value_style),
         Paragraph("Member ID:", label_style), Paragraph(member_id, value_style)],
        [Paragraph("From Savings Account:", label_style), Paragraph(savings_account_no, value_style),
         Paragraph("To FingerPay Wallet:", label_style), Paragraph(wallet_id, value_style)],
        [Paragraph("Registered Mobile:", label_style), Paragraph(f"+91 {registered_mobile}" if registered_mobile else "Verified", value_style),
         Paragraph("Branch:", label_style), Paragraph(branch, value_style)],
    ]
    meta_table = Table(meta_data, colWidths=[42*mm, 48*mm, 40*mm, 52*mm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAF6EB")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#E2D8C0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 8))

    # ── 3. Transfer Balances Table ──
    sav_b_str = f"Rs. {savings_before:,.2f}" if savings_before is not None else "—"
    sav_a_str = f"Rs. {savings_after:,.2f}" if savings_after is not None else "—"
    wal_b_str = f"Rs. {wallet_before:,.2f}" if wallet_before is not None else "—"
    wal_a_str = f"Rs. {wallet_after:,.2f}" if wallet_after is not None else "—"

    bal_data = [
        [Paragraph("Transfer Amount:", label_style), Paragraph(f"Rs. {amount:,.2f}", debit_style),
         Paragraph("Transfer Status:", label_style), Paragraph("SUCCESSFUL / व्यवहारीत", auth_val_style)],
        [Paragraph("Savings Balance (Before):", label_style), Paragraph(sav_b_str, value_style),
         Paragraph("Savings Balance (After):", label_style), Paragraph(sav_a_str, debit_style)],
        [Paragraph("Wallet Balance (Before):", label_style), Paragraph(wal_b_str, value_style),
         Paragraph("Wallet Balance (After):", label_style), Paragraph(wal_a_str, auth_val_style)],
    ]
    bal_table = Table(bal_data, colWidths=[42*mm, 48*mm, 40*mm, 52*mm])
    bal_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0FFF4")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#15803D")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#86EFAC")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(bal_table)
    story.append(Spacer(1, 8))

    # ── 4. Biometric Authentication Badge ──
    auth_data = [
        [Paragraph("Biometric Verification:", label_style), Paragraph("✓ FINGERPRINT VERIFIED & AUTHENTICATED", auth_val_style),
         Paragraph("Authorization:", label_style), Paragraph("Authorized by Registered Biometric Identity", auth_val_style)],
        [Paragraph("Account Holder Match:", label_style), Paragraph("100% Biometric Match with Account Holder", value_style),
         Paragraph("Mode:", label_style), Paragraph("Janhit Internal Biometric Transfer", value_style)],
    ]
    auth_table = Table(auth_data, colWidths=[42*mm, 48*mm, 40*mm, 52*mm])
    auth_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFDF7")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#D4AF37")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2D8C0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(auth_table)
    story.append(Spacer(1, 10))

    # ── 5. Footer Notice ──
    story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#7B1E1E")))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "ही रक्कम वर्ग प्रक्रिया नोंदणीकृत फिंगरप्रिंट पडताळणीनंतरच पूर्ण करण्यात आली आहे.",
        ParagraphStyle("authNoticeMr", fontSize=8.5, fontName="Helvetica-Bold", alignment=TA_CENTER, textColor=colors.HexColor("#7B1E1E"))
    ))
    story.append(Paragraph(
        "This transfer was completed only after registered biometric fingerprint verification.",
        ParagraphStyle("authNoticeEn", fontSize=8, fontName="Helvetica", alignment=TA_CENTER, textColor=colors.HexColor("#475569"))
    ))
    story.append(Paragraph("Official Transaction Receipt · Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala", footer_style))
    story.append(Paragraph("Official Support: +91 9209601901 · Email: janhitpatsanstha@gmail.com · © 2026", footer_style))

    doc.build(story)
    return filepath

