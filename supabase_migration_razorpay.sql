-- FingerPay – Razorpay Integration Migration
-- ============================================
-- Run this ONCE in the Supabase SQL Editor:
--   Project → SQL Editor → New Query → paste → Run
--
-- Safe to run multiple times (uses IF NOT EXISTS / IF NOT EXISTS guards).

ALTER TABLE transactions
  ADD COLUMN IF NOT EXISTS order_id       text,
  ADD COLUMN IF NOT EXISTS payment_id     text,
  ADD COLUMN IF NOT EXISTS currency       text DEFAULT 'INR',
  ADD COLUMN IF NOT EXISTS payment_method text DEFAULT 'Razorpay+Fingerprint';

-- Optional index for fast lookup by payment_id
CREATE INDEX IF NOT EXISTS idx_transactions_payment_id
  ON transactions (payment_id);

-- Verify
SELECT column_name, data_type
FROM   information_schema.columns
WHERE  table_name = 'transactions'
ORDER  BY ordinal_position;
