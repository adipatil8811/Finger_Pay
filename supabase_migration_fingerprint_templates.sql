-- FingerPay – Fingerprint Templates Schema Migration
-- ====================================================
-- Run this ONCE in the Supabase SQL Editor:
--   Project → SQL Editor → New Query → paste → Run
--
-- Safe to re-run (uses IF NOT EXISTS / ADD COLUMN IF NOT EXISTS guards).
-- Fixes: PGRST205 "Could not find table 'public.fingerprint_templates' in the schema cache"
--        caused by upserts referencing columns that do not exist yet.

-- ── fingerprint_templates ────────────────────────────────────────────────────
ALTER TABLE fingerprint_templates
  ADD COLUMN IF NOT EXISTS member_id            text,
  ADD COLUMN IF NOT EXISTS scanner_slot         int,
  ADD COLUMN IF NOT EXISTS scanner_template_id  int,
  ADD COLUMN IF NOT EXISTS sensor_slot_id       int,
  ADD COLUMN IF NOT EXISTS active               boolean NOT NULL DEFAULT true;

-- ── customers ────────────────────────────────────────────────────────────────
-- app writes scanner_slot, fingerprint_registered, template_hash after enrollment
ALTER TABLE customers
  ADD COLUMN IF NOT EXISTS scanner_slot            int,
  ADD COLUMN IF NOT EXISTS fingerprint_registered  boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS template_hash           text;

-- ── Verify columns are present ───────────────────────────────────────────────
SELECT column_name, data_type, column_default
FROM   information_schema.columns
WHERE  table_name IN ('fingerprint_templates', 'customers')
  AND  column_name IN (
         'member_id', 'scanner_slot', 'scanner_template_id',
         'sensor_slot_id', 'active',
         'fingerprint_registered', 'template_hash'
       )
ORDER  BY table_name, ordinal_position;
