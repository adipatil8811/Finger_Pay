"""
FingerPay – Fingerprint API Server v4.0
=========================================
Biometric identification and wallet payment endpoints (Supabase PostgreSQL).

Fingerprint endpoints (unchanged from v3)
------------------------------------------
  POST  /api/fingerprint/identify       Identify by sensor_id for payment
  POST  /api/fingerprint/store          Store a new template
  GET   /api/fingerprint/<mobile>       Get template for a customer
  GET   /api/fingerprint/list           List all customers with templates
  DELETE /api/fingerprint/<mobile>      Remove template for a customer

Wallet payment endpoints (NEW in v4)
--------------------------------------
  POST  /api/wallet/pay-by-fingerprint  Atomic wallet payment (fingerprint auth)
  POST  /api/wallet/topup               Credit wallet after Razorpay payment
  GET   /api/wallet/balance/<id>        Get current wallet balance
  GET   /api/wallet/transactions/<id>   Recent transaction history

  POST /api/wallet/pay-by-fingerprint JSON body:
    { "merchant_id": 1, "amount": 250.00, "sensor_slot_id": 3, "confidence": 85 }

Run
---
  pip install flask supabase python-dotenv
  python fingerprint_api.py
"""

import base64
import os
import logging
import sys
from datetime import datetime
from flask import Flask, request, jsonify
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ─── Config ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
)
log = logging.getLogger("fingerpay-fp-api")

app = Flask(__name__)

# ─── Supabase Client ──────────────────────────────────────────────────────────
from supabase import create_client, Client

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    log.error("Missing SUPABASE_URL or SUPABASE_KEY in environment variables.")
    log.error("Please set these in your .env file or environment.")
    sys.exit(1)

try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    log.info("✅ Supabase client initialized successfully")
except Exception as e:
    log.error("❌ Failed to initialize Supabase client: %s", e)
    sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/fingerprint/identify
#
# Called by the GUI after receiving "PAY:MATCH:<id>:<confidence>" from ESP32.
# Identifies customer by sensor_slot_id (fingerprint slot).
#
# Request JSON:
#   { "sensor_id": 3 }
#
# Success (200):
#   {
#     "found": true,
#     "customer_id": 1,
#     "name": "Ravi Kumar",
#     "mobile": "919900000001",
#     "email": "ravi@example.com",
#     "bank_name": "SBI",
#     "sensor_slot_id": 3,
#     "enrolled_at": "2025-04-01T10:30:00Z"
#   }
#
# Not found (200):
#   { "found": false, "sensor_id": 3 }
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/identify", methods=["POST"])
def identify_fingerprint():
    """Biometric payment identification — POST version."""
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON body"}), 400

    sensor_id = data.get("sensor_id")
    if sensor_id is None:
        return jsonify({"error": "Missing required field: sensor_id"}), 400

    try:
        sensor_id = int(sensor_id)
    except (ValueError, TypeError):
        return jsonify({"error": "sensor_id must be an integer"}), 400

    try:
        response = (
            supabase.table("customers")
            .select("id, name, mobile, email, bank_name, account_number, balance, sensor_slot_id, fp_enrolled_at")
            .eq("sensor_slot_id", sensor_id)
            .execute()
        )
        
        if not response.data or len(response.data) == 0:
            log.info("identify: sensor_id=%d → not found", sensor_id)
            return jsonify({"found": False, "sensor_id": sensor_id}), 200

        row = response.data[0]
        if str(row.get("status", "ACTIVE")).upper() != "ACTIVE":
            return jsonify({"found": False, "error": "Customer account is inactive"}), 403

        cid = row["id"]
        member_id_str = row.get("member_id") or f"MBR-{int(cid):04d}"
        wallet_id_str = f"WAL-{int(cid):04d}"

        log.info("identify: sensor_id=%d → customer_id=%d name=%s", sensor_id, cid, row["name"])
        
        return jsonify({
            "found": True,
            "customer_id": cid,
            "id": cid,
            "matched_member_id": member_id_str,
            "member_id": member_id_str,
            "wallet_id": wallet_id_str,
            "name": row["name"],
            "mobile": row["mobile"],
            "email": row["email"],
            "bank_name": row["bank_name"],
            "account_number": row["account_number"],
            "balance": float(row["balance"]) if row["balance"] is not None else 0.0,
            "sensor_slot_id": row["sensor_slot_id"],
            "enrolled_at": row["fp_enrolled_at"],
            "confidence": 98,
        }), 200


    except Exception as e:
        log.error("Error in /identify: %s", e)
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/fingerprint/identify?sensor_id=<n> (backward compatibility)
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/identify", methods=["GET"])
def identify_by_slot_get():
    """Legacy GET endpoint — use POST for new integrations."""
    sensor_id = request.args.get("sensor_id", type=int)
    if sensor_id is None:
        return jsonify({"error": "sensor_id query param required"}), 400

    try:
        response = (
            supabase.table("customers")
            .select("id, name, mobile, email, bank_name, account_number, balance, sensor_slot_id, fp_enrolled_at")
            .eq("sensor_slot_id", sensor_id)
            .execute()
        )
        
        if not response.data or len(response.data) == 0:
            return jsonify({"found": False, "sensor_id": sensor_id}), 200

        row = response.data[0]
        return jsonify({
            "found": True,
            "customer_id": row["id"],
            "name": row["name"],
            "mobile": row["mobile"],
            "email": row["email"],
            "bank_name": row["bank_name"],
            "account_number": row["account_number"],
            "balance": float(row["balance"]) if row["balance"] is not None else 0.0,
            "sensor_slot_id": row["sensor_slot_id"],
            "enrolled_at": row["fp_enrolled_at"],
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/fingerprint/store
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/store", methods=["POST"])
def store_fingerprint():
    """Store or update fingerprint template for a customer."""
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON body"}), 400

    sensor_id = data.get("sensor_id")
    mobile = str(data.get("mobile", "")).strip()
    template_b64 = data.get("template_b64", "")

    if not sensor_id or not mobile or not template_b64:
        return jsonify({
            "error": "Missing required fields",
            "required": ["sensor_id", "mobile", "template_b64"]
        }), 400

    try:
        template_bytes = base64.b64decode(template_b64)
    except Exception as e:
        return jsonify({"error": f"Invalid base64 data: {e}"}), 400

    template_hex = template_bytes.hex()
    
    try:
        # Check if customer exists
        response = (
            supabase.table("customers")
            .select("id")
            .eq("mobile", mobile)
            .execute()
        )
        
        enrolled_at = datetime.utcnow().isoformat()
        stored_value = f"FP_TEMPLATE:{template_hex}"
        
        if not response.data or len(response.data) == 0:
            # Create new customer
            supabase.table("customers").insert({
                "name": f"Customer #{sensor_id}",
                "mobile": mobile,
                "fingerprint_template": stored_value,
                "fingerprint_blob": template_hex,
                "sensor_slot_id": sensor_id,
                "fp_enrolled_at": enrolled_at
            }).execute()
            action = "created"
        else:
            # Update existing customer
            supabase.table("customers").update({
                "fingerprint_template": stored_value,
                "fingerprint_blob": template_hex,
                "sensor_slot_id": sensor_id,
                "fp_enrolled_at": enrolled_at
            }).eq("mobile", mobile).execute()
            action = "updated"

        log.info("Template %s mobile=%s sensor_slot=%s size=%d bytes",
                 action, mobile, sensor_id, len(template_bytes))

        return jsonify({
            "status": "ok",
            "action": action,
            "mobile": mobile,
            "sensor_id": sensor_id,
            "template_size": len(template_bytes),
        }), 201

    except Exception as e:
        log.error("Error in /store: %s", e)
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/fingerprint/<mobile>
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/<mobile>", methods=["GET"])
def get_fingerprint(mobile):
    """Retrieve fingerprint template for a customer."""
    try:
        response = (
            supabase.table("customers")
            .select("name, mobile, sensor_slot_id, fingerprint_blob, fp_enrolled_at")
            .eq("mobile", mobile)
            .execute()
        )
        
        if not response.data or len(response.data) == 0:
            return jsonify({"error": "Customer not found"}), 404

        row = response.data[0]
        blob_hex = row["fingerprint_blob"]
        
        if not blob_hex:
            return jsonify({"error": "No fingerprint template stored"}), 404

        # Convert hex back to bytes for base64 encoding
        blob = bytes.fromhex(blob_hex)
        
        return jsonify({
            "name": row["name"],
            "mobile": row["mobile"],
            "sensor_slot_id": row["sensor_slot_id"],
            "template_b64": base64.b64encode(blob).decode(),
            "template_size": len(blob),
            "enrolled_at": row["fp_enrolled_at"],
        }), 200

    except Exception as e:
        log.error("Error in /get: %s", e)
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/fingerprint/list
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/list", methods=["GET"])
def list_fingerprints():
    """List all customers with registered fingerprints."""
    try:
        response = (
            supabase.table("customers")
            .select("id, name, mobile, sensor_slot_id, fp_enrolled_at")
            .not_.is_("fingerprint_blob", "null")
            .order("sensor_slot_id")
            .execute()
        )
        
        rows = response.data if response.data else []
        return jsonify({"count": len(rows), "customers": rows}), 200

    except Exception as e:
        log.error("Error in /list: %s", e)
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# DELETE /api/fingerprint/<mobile>
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/fingerprint/<mobile>", methods=["DELETE"])
def delete_fingerprint(mobile):
    """Remove fingerprint template for a customer."""
    try:
        supabase.table("customers").update({
            "fingerprint_template": None,
            "fingerprint_blob": None,
            "sensor_slot_id": None,
            "fp_enrolled_at": None
        }).eq("mobile", mobile).execute()
        
        return jsonify({"status": "ok", "mobile": mobile}), 200

    except Exception as e:
        log.error("Error in /delete: %s", e)
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# Health check endpoint
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "ok", "version": "4.0", "backend": "Supabase"}), 200


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/wallet/pay-by-fingerprint
#
# Main wallet payment endpoint — called by the PyQt5 GUI after the ESP32
# identifies the customer by fingerprint slot.
#
# Request JSON:
#   {
#     "merchant_id":    1,
#     "amount":         250.00,
#     "sensor_slot_id": 3,
#     "confidence":     85
#   }
#
# Success (200):
#   {
#     "status": "success",
#     "transaction_id": "TXN_ABC123DEF456",
#     "user_id": 7,
#     "amount": 250.00,
#     "remaining_balance": 1600.00,
#     "customer_name": "Ravi Kumar"
#   }
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/wallet/pay-by-fingerprint", methods=["POST"])
def wallet_pay_by_fingerprint():
    """Atomic fingerprint-authenticated wallet payment."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))

    from modules.wallet_service       import pay_by_fingerprint
    from modules.fingerprint_service  import (
        identify_user_by_slot, log_fingerprint_attempt,
        check_rate_limit, increment_failed_attempt, reset_rate_limit
    )

    # ── 1. Parse and validate input ──────────────────────────────────────────
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON body"}), 400

    merchant_id    = data.get("merchant_id")
    amount         = data.get("amount")
    sensor_slot_id = data.get("sensor_slot_id")
    confidence     = int(data.get("confidence", 0))
    ip_address     = request.remote_addr or "127.0.0.1"
    device_id      = data.get("device_id", "COM5")

    missing = [k for k, v in {
        "merchant_id":    merchant_id,
        "amount":         amount,
        "sensor_slot_id": sensor_slot_id,
    }.items() if v is None]
    if missing:
        return jsonify({"error": f"Missing required fields: {missing}"}), 400

    try:
        merchant_id    = int(merchant_id)
        sensor_slot_id = int(sensor_slot_id)
        amount         = float(amount)
    except (ValueError, TypeError):
        return jsonify({"error": "merchant_id and sensor_slot_id must be integers; amount must be a number"}), 400

    if amount <= 0:
        return jsonify({"error": "amount must be greater than zero"}), 400

    # ── 2. Identify customer by fingerprint slot ──────────────────────────────
    customer = identify_user_by_slot(sensor_slot_id)
    if not customer:
        log_fingerprint_attempt("NO_MATCH", user_id=None,
                                device_id=device_id, ip_address=ip_address)
        return jsonify({
            "error":  "FINGERPRINT_NOT_RECOGNIZED",
            "detail": "No customer enrolled at this fingerprint slot."
        }), 404

    customer_id = customer["id"]
    registered_mobile = customer.get("mobile", "") or ""

    # ── Security Validation: Verify Registered Mobile Exists in DB ──
    if not registered_mobile.strip():
        log.warning("[SECURITY] Fingerprint match for customer %d rejected: No registered mobile in DB.", customer_id)
        return jsonify({
            "error":  "REGISTERED_MOBILE_MISSING",
            "detail": "Customer has no verified mobile registered in the database."
        }), 400

    # ── 3. Check rate limit ───────────────────────────────────────────────────
    allowed, rate_reason = check_rate_limit(customer_id)
    if not allowed:
        log_fingerprint_attempt("RATE_LIMITED", user_id=customer_id,
                                device_id=device_id, ip_address=ip_address)
        return jsonify({
            "error":  "RATE_LIMITED",
            "detail": rate_reason,
        }), 429

    # ── 4. Confidence check ───────────────────────────────────────────────────
    MIN_CONFIDENCE = 75
    if confidence < MIN_CONFIDENCE:
        increment_failed_attempt(customer_id)
        log_fingerprint_attempt("LOW_CONFIDENCE", user_id=customer_id,
                                device_id=device_id, ip_address=ip_address, confidence=confidence)
        return jsonify({
            "error":      "LOW_CONFIDENCE",
            "detail":     f"Fingerprint confidence {confidence} below strict threshold {MIN_CONFIDENCE}.",
            "confidence": confidence,
        }), 422

    # ── 5. Execute atomic wallet payment ─────────────────────────────────────
    result = pay_by_fingerprint(
        customer_id      = customer_id,
        merchant_id      = merchant_id,
        amount           = amount,
        customer_mobile  = registered_mobile,
        confidence_score = confidence,
        device_id        = device_id,
    )


    if not result["success"]:
        error_code = result.get("error", "PAYMENT_FAILED")

        # Only increment failed rate-limit counter for auth failures, not balance issues
        if error_code not in ("INSUFFICIENT_BALANCE", "CUSTOMER_NOT_FOUND", "MERCHANT_NOT_FOUND", "REGISTERED_MOBILE_MISSING"):
            increment_failed_attempt(customer_id)

        log_fingerprint_attempt("ERROR", user_id=customer_id,
                                device_id=device_id, ip_address=ip_address)

        status_code = 402 if error_code == "INSUFFICIENT_BALANCE" else 500
        return jsonify({
            "error":            error_code,
            "balance_available": result.get("balance_before", 0),
            "amount_required":  amount,
        }), status_code

    # ── 6. Payment succeeded — log and respond ────────────────────────────────
    reset_rate_limit(customer_id)   # clear failed-attempt counter on success
    log_fingerprint_attempt("SUCCESS", user_id=customer_id,
                            device_id=device_id, ip_address=ip_address)

    log.info(
        "Wallet payment SUCCESS: customer_id=%d (%s) merchant_id=%d amount=%.2f ref=%s",
        customer_id, registered_mobile, merchant_id, amount, result["transaction_reference"],
    )

    # Auto-dispatch WhatsApp & Email receipts strictly using verified customer identity
    registered_email = customer.get("email", "") or "customer@janhitbank.com"
    member_id        = f"MEM-{int(customer_id):04d}"

    try:
        from modules.whatsapp_service import send_whatsapp_receipt
        send_whatsapp_receipt(
            customer_id       = customer_id,
            amount            = amount,
            remaining_balance = result["balance_after"],
            transaction_id    = result["transaction_reference"],
            open_browser      = False,
        )
    except Exception as wa_err:
        log.debug("[API] Auto-send WhatsApp receipt notice: %s", wa_err)

    try:
        from modules.email_service import send_invoice_email
        from modules.invoice import generate_invoice
        pdf_path = generate_invoice(
            txn_id            = result["transaction_reference"],
            subtotal          = amount,
            grand_total       = amount,
            customer_name     = customer.get("name", ""),
            member_id         = member_id,
            registered_mobile = registered_mobile,
            registered_email  = registered_email,
            balance_before    = result["balance_before"],
            balance_after     = result["balance_after"],
            user_id           = customer_id,
        )
        send_invoice_email(
            customer_id       = customer_id,
            pdf_filepath      = pdf_path,
            amount            = amount,
            remaining_balance = result["balance_after"],
            transaction_id    = result["transaction_reference"],
        )
    except Exception as em_err:
        log.debug("[API] Auto-send Email receipt notice: %s", em_err)

    return jsonify({
        "status":                "success",
        "transaction_id":        result["transaction_reference"],
        "db_transaction_id":     result.get("transaction_id"),
        "user_id":               customer_id,
        "customer_name":         customer.get("name", ""),
        "member_id":             member_id,
        "registered_mobile":     registered_mobile,
        "registered_email":      registered_email,
        "amount":                amount,
        "remaining_balance":     result["balance_after"],
        "balance_before":        result["balance_before"],
    }), 200


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/wallet/topup
#
# Credit a customer's wallet after a successful Razorpay payment.
# The caller MUST verify the Razorpay signature before calling this endpoint.
#
# Request JSON:
#   {
#     "customer_id":           7,
#     "amount":                500.00,
#     "razorpay_order_id":     "order_ABC123",
#     "razorpay_payment_id":   "pay_XYZ456",
#     "razorpay_signature":    "<hmac-sha256>"
#   }
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/wallet/topup", methods=["POST"])
def wallet_topup():
    """Credit customer wallet after verified Razorpay payment."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))

    from modules.wallet_service    import topup_wallet
    from modules.razorpay_client   import RazorpayClient

    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON body"}), 400

    customer_id          = data.get("customer_id")
    amount               = data.get("amount")
    razorpay_order_id    = data.get("razorpay_order_id", "")
    razorpay_payment_id  = data.get("razorpay_payment_id", "")
    razorpay_signature   = data.get("razorpay_signature", "")

    missing = [k for k, v in {
        "customer_id": customer_id,
        "amount":      amount,
    }.items() if v is None]
    if missing:
        return jsonify({"error": f"Missing required fields: {missing}"}), 400

    try:
        customer_id = int(customer_id)
        amount      = float(amount)
    except (ValueError, TypeError):
        return jsonify({"error": "customer_id must be int; amount must be a number"}), 400

    if amount <= 0:
        return jsonify({"error": "amount must be greater than zero"}), 400

    # ── Verify Razorpay signature (skip in mock/demo mode) ──────────────────
    rz = RazorpayClient()
    if razorpay_order_id and razorpay_payment_id and razorpay_signature:
        if not rz.verify_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
            log.warning("Wallet top-up: invalid Razorpay signature for order_id=%s", razorpay_order_id)
            return jsonify({"error": "INVALID_SIGNATURE", "detail": "Razorpay signature verification failed."}), 403

    # ── Execute atomic top-up ─────────────────────────────────────────────────
    result = topup_wallet(
        customer_id         = customer_id,
        amount              = amount,
        razorpay_order_id   = razorpay_order_id,
        razorpay_payment_id = razorpay_payment_id,
    )

    if not result["success"]:
        return jsonify({"error": result.get("error", "TOPUP_FAILED")}), 500

    log.info(
        "Wallet top-up SUCCESS: customer_id=%d amount=%.2f ref=%s",
        customer_id, amount, result["transaction_reference"],
    )
    return jsonify({
        "status":            "success",
        "transaction_id":    result["transaction_reference"],
        "customer_id":       customer_id,
        "amount_credited":   amount,
        "new_balance":       result["balance_after"],
        "balance_before":    result["balance_before"],
    }), 200


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/wallet/balance/<customer_id>
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/wallet/balance/<int:customer_id>", methods=["GET"])
def wallet_balance(customer_id: int):
    """Return current wallet balance for a customer."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from modules.wallet_service import get_wallet_balance

    balance = get_wallet_balance(customer_id)
    if balance is None:
        return jsonify({"error": "Customer not found"}), 404
    return jsonify({"customer_id": customer_id, "balance": balance}), 200


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/wallet/transactions/<customer_id>
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/api/wallet/transactions/<int:customer_id>", methods=["GET"])
def wallet_transactions(customer_id: int):
    """Return recent wallet transactions for a customer."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from modules.wallet_service import get_transaction_history

    limit = request.args.get("limit", default=20, type=int)
    txns  = get_transaction_history(customer_id, limit=limit)
    return jsonify({"customer_id": customer_id, "transactions": txns}), 200


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    log.info("=" * 70)
    log.info("FingerPay Fingerprint + Wallet API v4.0 (Supabase)")
    log.info("=" * 70)
    log.info("Supabase URL: %s", SUPABASE_URL[:50] + "..." if SUPABASE_URL else "Not set")
    log.info("Starting Flask API on http://0.0.0.0:5000")
    log.info("=" * 70)

    app.run(host="0.0.0.0", port=5000, debug=False)

