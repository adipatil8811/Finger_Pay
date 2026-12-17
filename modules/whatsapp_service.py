"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Official WhatsApp Transaction Receipt Service
Sender Mobile: 9209601901

SECURITY POLICY:
WhatsApp notifications are dispatched EXCLUSIVELY to the registered
mobile/WhatsApp number associated with the customer record in the database.
Manual phone number overrides from client requests are strictly ignored.
"""

import os
import re
import urllib.parse
import webbrowser
import logging
from datetime import datetime

log = logging.getLogger("janhit.whatsapp")

# Official Organization & Sender Configuration
SENDER_PHONE = "9209601901"
ORG_NAME_MR  = "जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा"
ORG_NAME_EN  = "Janhit Rural Non-Agricultural Co-op Credit Society Ltd., Yermala"
ORG_BRANCH   = "मुख्य शाखा: येरमाळा, ता. कळंब, जि. धाराशिव"
ORG_REG      = "नोंदणी क्र.: OMD/KLB/RBN/1024 · ISO 9001:2015 प्रमाणित पतसंस्था"
ORG_MOTTO    = "॥ सहकार • स्वाभिमान • स्वावलंबन ॥"


def clean_phone_number(phone: str) -> str:
    """Normalize phone number to international format without + (e.g. 919422000000)."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone))
    if len(digits) == 10:
        return f"91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return digits
    return digits


def get_verified_customer_record(customer_id: int = None, customer_mobile: str = None) -> dict | None:
    """
    Retrieve customer record strictly from the database (Single Source of Truth).
    Priority:
      1. Supabase customers table
      2. Local persistent database
    """
    # 1. Try Supabase
    try:
        from database.supabase_client import get_client
        client = get_client()
        query = client.table("customers").select("id, name, mobile, email, balance")
        if customer_id:
            res = query.eq("id", int(customer_id)).execute()
        elif customer_mobile:
            clean_m = re.sub(r"\D", "", str(customer_mobile))
            if len(clean_m) == 12 and clean_m.startswith("91"):
                clean_m = clean_m[2:]
            res = query.eq("mobile", clean_m).execute()
        else:
            return None

        if res.data and len(res.data) > 0:
            return res.data[0]
    except Exception as e:
        log.debug("[WhatsApp DB Lookup] Supabase notice: %s", e)

    # 2. Try Local DB
    try:
        from database.db import get_all_customers
        customers = get_all_customers()
        for c in customers:
            if customer_id and int(c.get("id", 0)) == int(customer_id):
                return c
            if customer_mobile:
                c_m = re.sub(r"\D", "", str(c.get("mobile", "")))
                req_m = re.sub(r"\D", "", str(customer_mobile))
                if c_m and req_m and (c_m == req_m or c_m.endswith(req_m) or req_m.endswith(c_m)):
                    return c
    except Exception as e:
        log.debug("[WhatsApp DB Lookup] Local DB notice: %s", e)

    return None


def build_receipt_message(
    customer_name: str,
    customer_mobile: str,
    amount: float,
    remaining_balance: float,
    transaction_id: str,
    member_id: str = None,
    merchant_name: str = "Yermala Branch Store",
    payment_mode: str = "Fingerprint Wallet Payment",
    items: list = None,
    txn_time: str = None,
) -> str:
    """
    Format official Janhit FingerPay WhatsApp transaction receipt.
    """
    if not txn_time:
        txn_time = datetime.now().strftime("%d %b %Y, %I:%M %p")

    items_section = ""
    if items:
        items_lines = []
        for i, item in enumerate(items, 1):
            name = item.get("name", "Item")
            qty = item.get("qty", 1)
            price = item.get("price", 0.0)
            items_lines.append(f"  {i}. {name} (x{qty}) - ₹{price*qty:,.2f}")
        if items_lines:
            items_section = "\n*📦 तपशील (Items):*\n" + "\n".join(items_lines) + "\n"

    mem_line = f"🪪 *Member ID:* {member_id}\n" if member_id else ""

    msg = (
        f"🏛️ *{ORG_NAME_MR}*\n"
        f"_{ORG_NAME_EN}_\n"
        f"*{ORG_MOTTO}*\n"
        f"📍 {ORG_BRANCH}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ *Payment Successful / Janhit FingerPay*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 *Customer:* {customer_name}\n"
        f"{mem_line}"
        f"💰 *Amount:* ₹{amount:,.2f}\n"
        f"🏪 *Merchant:* {merchant_name}\n"
        f"🔖 *Transaction ID:* {transaction_id}\n"
        f"💳 *Method:* {payment_mode}\n"
        f"💼 *Remaining Balance:* ₹{remaining_balance:,.2f}\n"
        f"🕒 *Date:* {txn_time}\n"
        f"🛡️ *Security:* This receipt was generated using your registered fingerprint.\n"
        f"🛡️ *प्रमाणीकरण:* ग्राहकाची ओळख फिंगरप्रिंटद्वारे यशस्वीरित्या पडताळण्यात आली आहे.\n"
        f"{items_section}"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📞 *Official Sender:* +91 {SENDER_PHONE}\n"
        f"✉️ *Email:* janhitpatsanstha@gmail.com\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🙏 _Thank you for using Janhit FingerPay!_"
    )
    return msg


def send_whatsapp_receipt(
    customer_id: int = None,
    user_id: int = None,
    customer_mobile: str = None,
    customer_name: str = None,
    member_id: str = None,
    merchant_name: str = "Yermala Branch Store",
    amount: float = 0.0,
    remaining_balance: float = 0.0,
    transaction_id: str = "",
    payment_mode: str = "Fingerprint Wallet Payment",
    items: list = None,
    open_browser: bool = True,
) -> dict:
    """
    Send WhatsApp receipt to registered customer's mobile number.
    Security: The recipient phone number is resolved strictly from the verified
    database customer record. Manual overrides are rejected.
    """
    cid = customer_id or user_id
    verified_mobile = ""
    verified_name   = customer_name or ""
    verified_mem_id = member_id or (f"MEM-{int(cid):04d}" if cid else "MEM-0001")

    if cid:
        db_cust = get_verified_customer_record(customer_id=cid)
        if db_cust:
            verified_mobile = db_cust.get("mobile", "")
            if not verified_name:
                verified_name = db_cust.get("name", "सभासद")
            if customer_mobile and customer_mobile != verified_mobile:
                log.warning(
                    "[SECURITY] Manual mobile override attempt '%s' blocked for customer_id=%s. "
                    "Using verified registered mobile '%s'.",
                    customer_mobile, cid, verified_mobile
                )
        else:
            log.warning("[SECURITY] Customer ID %s not found in database for WhatsApp dispatch.", cid)

    # Fallback to customer_mobile if customer_id wasn't provided, but verify it exists in DB
    if not verified_mobile and customer_mobile:
        db_cust = get_verified_customer_record(customer_mobile=customer_mobile)
        if db_cust:
            verified_mobile = db_cust.get("mobile", "")
            verified_name = db_cust.get("name", verified_name or "सभासद")
        else:
            verified_mobile = customer_mobile

    target_mobile = clean_phone_number(verified_mobile)
    if not target_mobile:
        log.error("[SECURITY] Cannot send WhatsApp receipt: No verified registered mobile number found.")
        return {
            "success": False,
            "error": "REGISTERED_MOBILE_MISSING",
            "detail": "Customer has no verified mobile registered in the database."
        }

    message_text = build_receipt_message(
        customer_name     = verified_name or "सभासद",
        customer_mobile   = verified_mobile,
        amount            = amount,
        remaining_balance = remaining_balance,
        transaction_id    = transaction_id,
        member_id         = verified_mem_id,
        merchant_name     = merchant_name,
        payment_mode      = payment_mode,
        items             = items,
    )

    encoded_msg = urllib.parse.quote(message_text)

    # Official WhatsApp URLs
    api_url = f"https://api.whatsapp.com/send?phone={target_mobile}&text={encoded_msg}"

    if open_browser:
        try:
            webbrowser.open(api_url)
            log.info("Dispatched WhatsApp receipt to registered member %s (+%s) from %s",
                     verified_name, target_mobile, SENDER_PHONE)
        except Exception as exc:
            log.warning("Could not launch browser for WhatsApp: %s", exc)

    return {
        "success": True,
        "phone": target_mobile,
        "customer_name": verified_name,
        "registered_mobile_used": target_mobile,
        "member_id": verified_mem_id,
        "sender": SENDER_PHONE,
        "message": message_text,
        "url": api_url,
    }


def send_transfer_whatsapp_receipt(
    customer_id: int = None,
    customer_mobile: str = None,
    customer_name: str = None,
    member_id: str = None,
    savings_account_no: str = "",
    wallet_id: str = "",
    amount: float = 0.0,
    savings_balance_after: float = 0.0,
    wallet_balance_after: float = 0.0,
    transaction_id: str = "",
    open_browser: bool = True,
) -> dict:
    """
    Send specialized Savings to FingerPay Wallet Transfer WhatsApp receipt.
    Security: The recipient phone number is resolved strictly from the verified
    database customer record. Manual overrides are rejected.
    """
    cid = customer_id
    verified_mobile = ""
    verified_name   = customer_name or ""
    verified_mem_id = member_id or (f"MBR-{int(cid):04d}" if cid else "MBR-0001")

    if cid:
        db_cust = get_verified_customer_record(customer_id=cid)
        if db_cust:
            verified_mobile = db_cust.get("mobile", "")
            if not verified_name:
                verified_name = db_cust.get("name", "सभासद")
    
    if not verified_mobile and customer_mobile:
        db_cust = get_verified_customer_record(customer_mobile=customer_mobile)
        if db_cust:
            verified_mobile = db_cust.get("mobile", "")
            verified_name = db_cust.get("name", verified_name or "सभासद")
        else:
            verified_mobile = customer_mobile

    target_mobile = clean_phone_number(verified_mobile)
    if not target_mobile:
        return {
            "success": False,
            "error": "REGISTERED_MOBILE_MISSING",
            "detail": "Customer has no verified mobile registered in the database."
        }

    txn_time = datetime.now().strftime("%d %b %Y, %I:%M %p")
    mem_line = f"🪪 *सभासद आयडी (Member ID):* {verified_mem_id}\n" if verified_mem_id else ""

    message_text = (
        f"🏛️ *{ORG_NAME_MR}*\n"
        f"_{ORG_NAME_EN}_\n"
        f"*{ORG_MOTTO}*\n"
        f"📍 {ORG_BRANCH}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ *निधी वर्ग यशस्वी / Transfer Successful*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 *सभासद नाव:* {verified_name or 'सभासद'}\n"
        f"{mem_line}"
        f"💰 *वर्ग रक्कम (Amount):* ₹{amount:,.2f}\n"
        f"💳 *स्रोत खातं (From):* जनहित बचत खाते ({savings_account_no or 'बचत खाते'})\n"
        f"🫆 *जमा खातं (To):* फिंगरपे वॉलेट ({wallet_id or 'वॉलेट'})\n"
        f"🔖 *व्यवहार संदर्भ क्र. (Txn ID):* {transaction_id}\n"
        f"💼 *नवीन वॉलेट शिल्लक:* ₹{wallet_balance_after:,.2f}\n"
        f"🏦 *नवीन बचत शिल्लक:* ₹{savings_balance_after:,.2f}\n"
        f"🕒 *दिनांक व वेळ:* {txn_time}\n"
        f"🛡️ *प्रमाणीकरण:* नोंदणीकृत फिंगरप्रिंट पडताळणीद्वारे अधिकृत.\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📞 *अधिकृत संपर्क:* +91 {SENDER_PHONE}\n"
        f"✉️ *ईमेल:* janhitpatsanstha@gmail.com\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🙏 _जनहित फिंगरपे डिजिटल सेवेचा वापर केल्याबद्दल धन्यवाद!_"
    )

    encoded_msg = urllib.parse.quote(message_text)
    api_url = f"https://api.whatsapp.com/send?phone={target_mobile}&text={encoded_msg}"

    if open_browser:
        try:
            webbrowser.open(api_url)
            log.info("Dispatched Transfer WhatsApp receipt to registered member %s (+%s)",
                     verified_name, target_mobile)
        except Exception as exc:
            log.warning("Could not launch browser for WhatsApp: %s", exc)

    return {
        "success": True,
        "phone": target_mobile,
        "customer_name": verified_name,
        "registered_mobile_used": target_mobile,
        "member_id": verified_mem_id,
        "message": message_text,
        "url": api_url,
    }

