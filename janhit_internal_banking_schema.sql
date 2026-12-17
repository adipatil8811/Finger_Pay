-- =============================================================================
-- Janhit Gramin Bigarsheti Sahakari Patsanstha Maryadit, Yermala
-- जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
-- =============================================================================
-- Janhit Internal Banking & Biometric Wallet Database Schema
-- Run this in Supabase SQL Editor to establish internal banking tables.
-- =============================================================================

-- 1. Members Table (Core Cooperative Society Members)
create table if not exists members (
    id bigint generated always as identity primary key,
    member_id text unique not null,
    full_name text not null,
    account_number text unique not null,
    mobile text unique not null,
    email text,
    fingerprint_template text,
    branch text not null default 'येरमाळा (Yermala)',
    status text not null default 'ACTIVE' check (status in ('ACTIVE', 'SUSPENDED', 'CLOSED')),
    created_at timestamptz not null default now()
);

create table if not exists fingerprint_templates (
    fingerprint_id bigint generated always as identity primary key,
    customer_id bigint references members(id) on delete cascade,
    finger_type text not null default 'THUMB',
    encrypted_template text not null,
    template_hash text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 2. Janhit Internal Savings Accounts (Core Member Deposit Accounts)
create table if not exists janhit_accounts (
    account_number text primary key,
    member_id bigint references members(id) on delete cascade,
    account_type text not null default 'SAVINGS' check (account_type in ('SAVINGS', 'CURRENT', 'RECURRING', 'FIXED_DEPOSIT')),
    balance numeric(12, 2) not null default 0.00 check (balance >= 0),
    status text not null default 'ACTIVE' check (status in ('ACTIVE', 'FROZEN', 'DORMANT')),
    updated_at timestamptz not null default now()
);

-- 3. FingerPay Wallets (Internal Biometric POS Payment Wallets)
create table if not exists wallets (
    wallet_id text primary key,
    member_id bigint unique references members(id) on delete cascade,
    balance numeric(12, 2) not null default 0.00 check (balance >= 0),
    updated_at timestamptz not null default now()
);

-- 4. Janhit Savings Account Transactions (Core Passbook Ledger)
create table if not exists account_transactions (
    transaction_id bigint generated always as identity primary key,
    account_number text references janhit_accounts(account_number),
    type text not null check (type in ('DEBIT', 'CREDIT')),
    amount numeric(12, 2) not null check (amount > 0),
    balance_after numeric(12, 2) not null,
    narration text not null,
    reference_number text,
    created_at timestamptz not null default now()
);

-- 5. FingerPay Wallet Transactions (Wallet Passbook Ledger)
create table if not exists wallet_transactions (
    transaction_id bigint generated always as identity primary key,
    member_id bigint references members(id),
    type text not null check (type in ('CREDIT', 'DEBIT')),
    amount numeric(12, 2) not null check (amount > 0),
    balance_after numeric(12, 2) not null,
    source text not null check (source in ('JANHIT_ACCOUNT', 'MERCHANT_PAYMENT', 'REFUND', 'CASH_DEPOSIT', 'WITHDRAWAL_TO_ACCOUNT')),
    reference_number text unique not null,
    created_at timestamptz not null default now()
);

-- 6. Merchant Transactions (POS Billing & Counter Settlements)
create table if not exists merchant_transactions (
    transaction_id bigint generated always as identity primary key,
    merchant_id bigint not null default 1,
    member_id bigint references members(id),
    amount numeric(12, 2) not null check (amount > 0),
    fingerprint_verified boolean not null default true,
    invoice_number text unique not null,
    created_at timestamptz not null default now()
);

-- Row Level Security
alter table members enable row level security;
alter table fingerprint_templates enable row level security;
alter table janhit_accounts enable row level security;
alter table wallets enable row level security;
alter table account_transactions enable row level security;
alter table wallet_transactions enable row level security;
alter table merchant_transactions enable row level security;

create policy "janhit_app_members" on members for all using (true) with check (true);
create policy "janhit_app_fingerprints" on fingerprint_templates for all using (true) with check (true);
create policy "janhit_app_accounts" on janhit_accounts for all using (true) with check (true);
create policy "janhit_app_wallets" on wallets for all using (true) with check (true);
create policy "janhit_app_acc_txn" on account_transactions for all using (true) with check (true);
create policy "janhit_app_wal_txn" on wallet_transactions for all using (true) with check (true);
create policy "janhit_app_mer_txn" on merchant_transactions for all using (true) with check (true);
