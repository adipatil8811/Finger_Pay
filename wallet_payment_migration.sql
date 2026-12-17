-- FingerPay – Wallet Payment System Migration
-- =============================================
-- Run this in the Supabase SQL Editor ONCE:
--   Project → SQL Editor → New Query → paste → Run
--
-- Safe to run multiple times — all statements use IF NOT EXISTS guards.
-- =============================================

-- ─── 1. Merchants table ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS merchants (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name           TEXT NOT NULL,
    wallet_balance NUMERIC(12, 2) NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed default POS merchant if not already present
INSERT INTO merchants (name, wallet_balance)
SELECT 'FingerPay Store', 0.00
WHERE NOT EXISTS (SELECT 1 FROM merchants LIMIT 1);

-- ─── 2. Rate-limiting columns on customers ────────────────────────────────────
ALTER TABLE customers
    ADD COLUMN IF NOT EXISTS fp_attempt_count  INT          NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS fp_lockout_until  TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS updated_at        TIMESTAMPTZ  DEFAULT NOW();

-- ─── 3. Wallet transactions table ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS wallet_transactions (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transaction_reference TEXT UNIQUE NOT NULL,
    sender_user_id        BIGINT REFERENCES customers(id) ON DELETE SET NULL,
    receiver_merchant_id  BIGINT REFERENCES merchants(id) ON DELETE SET NULL,
    amount                NUMERIC(10, 2) NOT NULL CHECK (amount > 0),
    transaction_type      TEXT NOT NULL CHECK (transaction_type IN ('PAYMENT', 'TOPUP', 'REFUND')),
    status                TEXT NOT NULL CHECK (status IN ('SUCCESS', 'FAILED', 'REVERSED')),
    balance_before        NUMERIC(10, 2),
    balance_after         NUMERIC(10, 2),
    razorpay_order_id     TEXT,
    razorpay_payment_id   TEXT,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_wt_sender   ON wallet_transactions (sender_user_id);
CREATE INDEX IF NOT EXISTS idx_wt_receiver ON wallet_transactions (receiver_merchant_id);
CREATE INDEX IF NOT EXISTS idx_wt_ref      ON wallet_transactions (transaction_reference);

-- ─── 4. Fingerprint authentication logs ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS fingerprint_logs (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT REFERENCES customers(id) ON DELETE SET NULL,
    result     TEXT NOT NULL CHECK (result IN ('SUCCESS', 'NO_MATCH', 'LOW_CONFIDENCE', 'RATE_LIMITED', 'ERROR')),
    device_id  TEXT,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fl_user_id ON fingerprint_logs (user_id);
CREATE INDEX IF NOT EXISTS idx_fl_result  ON fingerprint_logs (result);

-- ─── 5. Row Level Security ────────────────────────────────────────────────────
ALTER TABLE merchants            ENABLE ROW LEVEL SECURITY;
ALTER TABLE wallet_transactions  ENABLE ROW LEVEL SECURITY;
ALTER TABLE fingerprint_logs     ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "fingerpay_app_access" ON merchants;
DROP POLICY IF EXISTS "fingerpay_app_access" ON wallet_transactions;
DROP POLICY IF EXISTS "fingerpay_app_access" ON fingerprint_logs;

CREATE POLICY "fingerpay_app_access" ON merchants           FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "fingerpay_app_access" ON wallet_transactions FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "fingerpay_app_access" ON fingerprint_logs    FOR ALL USING (true) WITH CHECK (true);

-- ─── 6. Atomic wallet payment RPC function ────────────────────────────────────
-- Called via: supabase.rpc('process_wallet_payment', {...})
-- Executes atomically inside a single PostgreSQL transaction.
--
-- Returns JSON:
--   SUCCESS: { "success": true, "balance_before": X, "balance_after": Y, "transaction_id": N }
--   FAILURE: { "success": false, "error": "INSUFFICIENT_BALANCE" | "CUSTOMER_NOT_FOUND" | ... }
CREATE OR REPLACE FUNCTION process_wallet_payment(
    p_customer_id  BIGINT,
    p_merchant_id  BIGINT,
    p_amount       NUMERIC,
    p_txn_ref      TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_balance_before  NUMERIC;
    v_balance_after   NUMERIC;
    v_transaction_id  BIGINT;
BEGIN
    -- Lock customer row to prevent concurrent double-spending
    SELECT balance INTO v_balance_before
    FROM   customers
    WHERE  id = p_customer_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('success', false, 'error', 'CUSTOMER_NOT_FOUND');
    END IF;

    -- Verify merchant exists and lock row
    PERFORM 1 FROM merchants WHERE id = p_merchant_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('success', false, 'error', 'MERCHANT_NOT_FOUND');
    END IF;

    -- Reject if insufficient funds
    IF v_balance_before < p_amount THEN
        RETURN jsonb_build_object(
            'success',        false,
            'error',          'INSUFFICIENT_BALANCE',
            'balance_before', v_balance_before,
            'required',       p_amount
        );
    END IF;

    v_balance_after := v_balance_before - p_amount;

    -- Deduct from customer wallet
    UPDATE customers
    SET    balance    = v_balance_after,
           updated_at = NOW()
    WHERE  id = p_customer_id;

    -- Credit merchant wallet
    UPDATE merchants
    SET    wallet_balance = wallet_balance + p_amount,
           updated_at     = NOW()
    WHERE  id = p_merchant_id;

    -- Record transaction
    INSERT INTO wallet_transactions (
        transaction_reference,
        sender_user_id,
        receiver_merchant_id,
        amount,
        transaction_type,
        status,
        balance_before,
        balance_after
    ) VALUES (
        p_txn_ref,
        p_customer_id,
        p_merchant_id,
        p_amount,
        'PAYMENT',
        'SUCCESS',
        v_balance_before,
        v_balance_after
    )
    RETURNING id INTO v_transaction_id;

    RETURN jsonb_build_object(
        'success',        true,
        'transaction_id', v_transaction_id,
        'balance_before', v_balance_before,
        'balance_after',  v_balance_after
    );

EXCEPTION WHEN OTHERS THEN
    RETURN jsonb_build_object('success', false, 'error', SQLERRM);
END;
$$;

-- ─── 7. Atomic wallet top-up function (Razorpay credits) ─────────────────────
CREATE OR REPLACE FUNCTION process_wallet_topup(
    p_customer_id       BIGINT,
    p_amount            NUMERIC,
    p_txn_ref           TEXT,
    p_razorpay_order_id TEXT,
    p_razorpay_pay_id   TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_balance_before NUMERIC;
    v_balance_after  NUMERIC;
    v_transaction_id BIGINT;
BEGIN
    SELECT balance INTO v_balance_before
    FROM   customers
    WHERE  id = p_customer_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('success', false, 'error', 'CUSTOMER_NOT_FOUND');
    END IF;

    v_balance_after := v_balance_before + p_amount;

    UPDATE customers
    SET    balance    = v_balance_after,
           updated_at = NOW()
    WHERE  id = p_customer_id;

    INSERT INTO wallet_transactions (
        transaction_reference,
        sender_user_id,
        receiver_merchant_id,
        amount,
        transaction_type,
        status,
        balance_before,
        balance_after,
        razorpay_order_id,
        razorpay_payment_id
    ) VALUES (
        p_txn_ref,
        p_customer_id,
        NULL,
        p_amount,
        'TOPUP',
        'SUCCESS',
        v_balance_before,
        v_balance_after,
        p_razorpay_order_id,
        p_razorpay_pay_id
    )
    RETURNING id INTO v_transaction_id;

    RETURN jsonb_build_object(
        'success',        true,
        'transaction_id', v_transaction_id,
        'balance_before', v_balance_before,
        'balance_after',  v_balance_after
    );

EXCEPTION WHEN OTHERS THEN
    RETURN jsonb_build_object('success', false, 'error', SQLERRM);
END;
$$;

-- ─── 8. Verify ────────────────────────────────────────────────────────────────
SELECT 'Migration complete.' AS status;
SELECT table_name FROM information_schema.tables
WHERE  table_schema = 'public'
  AND  table_name   IN ('merchants', 'wallet_transactions', 'fingerprint_logs')
ORDER  BY table_name;
