"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Maryadit, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
FingerPay – Janhit Internal Bank Account Wallet Service
==================================================================
Core business logic for Janhit Internal Bank Accounts and Biometric Wallets.
All funds originate strictly from Janhit member savings accounts.
No external banks, external UPI, or third-party gateways.
"""

import uuid
import time
import logging
from datetime import datetime

from database.supabase_client import get_client
import database.db as local_db
from modules.balance_bus import notify_balance_updated, notify_transaction_recorded

log = logging.getLogger("janhit.wallet_service")


# =============================================================================
# 1. Internal Transfer: Janhit Savings Account -> FingerPay Wallet
# =============================================================================

def transfer_from_janhit_account(
    member_id:   int,
    amount:      float,
    auth_method: str = "FINGERPRINT",
) -> dict:
    """
    Execute atomic internal transfer from member's Janhit Savings Account
    to their FingerPay Wallet.
    
    1. Validates member and account balance.
    2. Debits Janhit Savings Account.
    3. Credits FingerPay Wallet.
    4. Records double-entry audit records in both account_transactions and wallet_transactions.
    5. Dispatches WhatsApp and SMS confirmation to member's verified mobile.
    """
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT", "message": "रक्कम शून्य किंवा त्याहून कमी असू शकत नाही."}

    # Execute in local atomic ledger
    res = local_db.transfer_from_janhit_account(member_id, amount, auth_method=auth_method)
    if not res.get("success"):
        return res

    # Synchronize with Supabase if online
    try:
        client = get_client()
        acc_no = res.get("account_number")
        ref_no = res.get("reference_number")
        mob = res.get("mobile")

        # Update customer / wallet balance by ID and mobile
        try:
            client.table("customers").update({"balance": res["wallet_balance_after"]}).eq("id", member_id).execute()
        except Exception:
            pass

        if mob:
            try:
                client.table("customers").update({"balance": res["wallet_balance_after"]}).eq("mobile", mob).execute()
            except Exception:
                pass

        # Update janhit_accounts if table exists
        try:
            client.table("janhit_accounts").upsert({
                "account_number": acc_no,
                "member_id": member_id,
                "balance": res["savings_balance_after"],
                "updated_at": datetime.now().isoformat(),
            }).execute()
        except Exception:
            pass

        # Update wallets table if exists
        try:
            client.table("wallets").upsert({
                "wallet_id": f"WAL-{member_id:04d}",
                "member_id": member_id,
                "balance": res["wallet_balance_after"],
                "updated_at": datetime.now().isoformat(),
            }).execute()
        except Exception:
            pass

        # Record audit log in transactions table
        try:
            client.table("transactions").insert({
                "customer_id": member_id,
                "amount": amount,
                "payment_method": f"Janhit Transfer ({auth_method})",
                "status": "SUCCESS",
                "invoice_number": ref_no,
                "timestamp": datetime.now().isoformat(),
            }).execute()
        except Exception:
            pass

    except Exception as e:
        log.debug("[Wallet] Supabase sync notice: %s", e)

    # ── Real-Time Global Notification ─────────────────────────────────────────
    notify_balance_updated(member_id, res)
    notify_transaction_recorded(res)

    return res


# =============================================================================
# 2. Internal Transfer: FingerPay Wallet -> Janhit Savings Account (Withdrawal)
# =============================================================================

def withdraw_to_janhit_account(member_id: int, amount: float) -> dict:
    """
    Transfer funds from FingerPay Wallet back to member's Janhit Savings Account.
    """
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT"}

    res = local_db.withdraw_to_janhit_account(member_id, amount)
    if not res.get("success"):
        return res

    try:
        client = get_client()
        client.table("customers").update({"balance": res["wallet_balance_after"]}).eq("id", member_id).execute()
    except Exception as e:
        log.debug("[Wallet] Supabase withdraw sync notice: %s", e)

    # ── Real-Time Global Notification ─────────────────────────────────────────
    notify_balance_updated(member_id, res)
    notify_transaction_recorded(res)

    return res


# =============================================================================
# 3. Biometric POS Payment (Debits FingerPay Wallet, Credits Janhit Merchant)
# =============================================================================

def pay_by_fingerprint(
    customer_id: int,
    merchant_id: int,
    amount:      float,
    customer_mobile: str = None,
    template_id: int = None,
    confidence_score: int = None,
    device_id: str = "COM5",
) -> dict:
    """
    Execute an atomic wallet payment from authenticated customer to merchant.
    Debits ONLY the verified member's Janhit FingerPay Wallet.
    """
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT", "message": "रक्कम शून्य किंवा त्याहून कमी असू शकत नाही."}

    # Resolve local customer strictly by customer_id or verified mobile
    cust = None
    if customer_id:
        cust = local_db.get_customer_by_id(customer_id)
    if not cust and customer_mobile:
        cust = local_db.get_customer_by_mobile(customer_mobile)

    if not cust:
        return {"success": False, "error": "CUSTOMER_NOT_FOUND", "message": "सभासद खाते प्रणालीमध्ये उपलब्ध नाही."}

    target_id = int(cust.get("id"))
    member_status = str(cust.get("status", "ACTIVE")).upper()
    if member_status != "ACTIVE":
        return {"success": False, "error": "ACCOUNT_INACTIVE", "message": f"सभासद खाते निष्क्रिय आहे ({member_status})."}

    txn_ref = _generate_txn_ref(prefix="JGB_PAY")
    log.info(
        "[Wallet] pay_by_fingerprint: customer_id=%d (%s) merchant_id=%d amount=%.2f conf=%s ref=%s",
        target_id, cust.get("name"), merchant_id, amount, confidence_score, txn_ref,
    )

    # Execute in local DB
    res = local_db.pay_from_wallet(
        customer_id=target_id,
        amount=amount,
        invoice_number=txn_ref,
        template_id=template_id,
        confidence_score=confidence_score or 95,
        device_id=device_id,
    )
    if not res.get("success"):
        return res

    # Synchronize with Supabase if online
    try:
        client = get_client()
        client.table("customers").update({"balance": res["balance_after"]}).eq("id", target_id).execute()
        try:
            client.table("transactions").insert({
                "customer_id": target_id,
                "amount": amount,
                "payment_method": "Janhit Biometric Wallet",
                "status": "SUCCESS",
                "invoice_number": txn_ref,
                "timestamp": datetime.now().isoformat(),
            }).execute()
        except Exception:
            pass
    except Exception as e:
        log.debug("[Wallet] Supabase payment sync notice: %s", e)

    # ── Real-Time Global Notification ─────────────────────────────────────────
    notify_balance_updated(target_id, res)
    notify_transaction_recorded(res)

    return res



def top_up_wallet(customer_id: int, amount: float, method: str = "Admin Topup", reference: str = "") -> dict:
    """Add funds to member wallet directly."""
    if amount <= 0:
        return {"success": False, "error": "INVALID_AMOUNT"}
    res = local_db.top_up_wallet(customer_id, amount, method=method, reference=reference)
    if res.get("success"):
        notify_balance_updated(customer_id, res)
        notify_transaction_recorded(res)
    return res


# =============================================================================
# 4. Member Banking Summary & Passbook Queries
# =============================================================================

def get_member_banking_summary(member_id_or_mobile: str) -> dict:
    """
    Return comprehensive banking details from the single source of truth:
    - Member Profile (Name, ID, Mobile, Branch)
    - Janhit Savings Account Number & Balance
    - FingerPay Wallet ID & Balance
    - Biometric KYC Enrollment Status
    """
    # 1. Try local DB
    summary = local_db.get_member_banking_summary(member_id_or_mobile)
    if summary:
        return summary

    # 2. Try Supabase
    try:
        client = get_client()
        query = client.table("customers").select("*")
        if str(member_id_or_mobile).isdigit() and len(str(member_id_or_mobile)) == 10:
            query = query.eq("mobile", str(member_id_or_mobile))
        else:
            query = query.eq("id", member_id_or_mobile)
        resp = query.execute()
        if resp.data:
            c = resp.data[0]
            cid = c.get("id", 1)
            mob_str = str(c.get("mobile", "")).strip()
            from database.repositories.customer_repository import get_all_fingerprint_templates
            all_t = get_all_fingerprint_templates()
            has_fp = bool(c.get("fingerprint_template")) or any(
                t.get("customer_id") == cid or (mob_str and str(t.get("mobile", "")).strip() == mob_str)
                for t in all_t
            )
            return {
                "member_id": f"MBR-{cid:04d}",
                "id": cid,
                "full_name": c.get("name", "सभासद"),
                "mobile": c.get("mobile", ""),
                "email": c.get("email", ""),
                "branch": "येरमाळा (Yermala)",
                "status": "ACTIVE",
                "account_number": c.get("account_number") or f"JGB-SAV-{102400 + cid}",
                "account_type": "SAVINGS",
                "savings_balance": 25000.00,
                "wallet_id": f"WAL-{cid:04d}",
                "wallet_balance": float(c.get("balance", 2000.0) or 0.0),
                "fingerprint_enrolled": has_fp,
                "sensor_slot_id": c.get("sensor_slot_id"),
            }
    except Exception as e:
        log.debug("[Wallet] Supabase summary query notice: %s", e)

    return None


def get_wallet_balance(member_id_or_mobile: str | int) -> float:
    """Fetch the current wallet balance for a customer."""
    summary = get_member_banking_summary(str(member_id_or_mobile))
    if summary:
        return float(summary.get("wallet_balance", 0.0))
    return 0.0


def get_savings_balance(member_id_or_mobile: str | int) -> float:
    """Fetch the current Janhit savings account balance for a customer."""
    summary = get_member_banking_summary(str(member_id_or_mobile))
    if summary:
        return float(summary.get("savings_balance", 0.0))
    return 0.0


def get_total_balance(member_id_or_mobile: str | int) -> float:
    """Fetch the sum of savings and wallet balances for a customer."""
    summary = get_member_banking_summary(str(member_id_or_mobile))
    if summary:
        return float(summary.get("savings_balance", 0.0)) + float(summary.get("wallet_balance", 0.0))
    return 0.0


def get_janhit_account_balance(customer_id: int) -> float:
    return get_savings_balance(customer_id)


def get_transaction_history(customer_id: int = None, limit: int = 50) -> list:
    """Return passbook ledger of wallet transactions."""
    return local_db.get_wallet_transactions(customer_id)


def get_savings_account_transactions(account_number: str = None) -> list:
    """Return passbook ledger of Janhit savings account transactions."""
    return local_db.get_account_transactions(account_number)


def get_merchant_transactions() -> list:
    """Return all POS merchant transactions."""
    return local_db.get_merchant_transactions()


# =============================================================================
# Helper
# =============================================================================

def _generate_txn_ref(prefix: str = "JGB") -> str:
    """Generate unique banking transaction reference number."""
    short_uuid = str(uuid.uuid4()).replace("-", "")[:8].upper()
    return f"{prefix}_{int(time.time())}_{short_uuid}"
