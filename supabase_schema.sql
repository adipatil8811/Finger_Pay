-- FingerPay Supabase Schema
-- Run this in the Supabase SQL Editor (Project > SQL Editor > New query)

create table if not exists users (
    id bigint generated always as identity primary key,
    username text unique not null,
    password_hash text not null,
    role text not null check (role in ('admin', 'cashier')),
    created_at timestamptz not null default now()
);

create table if not exists products (
    barcode text primary key,
    name text not null,
    price numeric(10, 2) not null,
    gst numeric(4, 2) not null default 0,
    created_at timestamptz not null default now()
);

create table if not exists customers (
    id bigint generated always as identity primary key,
    name text not null,
    mobile text unique not null,
    email text,
    bank_name text,
    account_number text,
    balance numeric(10, 2) not null default 0,
    fingerprint_template text,
    fingerprint_blob text,
    sensor_slot_id int,
    fp_enrolled_at timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists fingerprint_templates (
    fingerprint_id bigint generated always as identity primary key,
    customer_id bigint references customers(id) on delete cascade,
    finger_type text not null default 'THUMB',
    encrypted_template text not null,
    template_hash text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists otp_codes (
    id bigint generated always as identity primary key,
    mobile text not null,
    email text,
    otp text not null,
    expires_at timestamptz not null,
    created_at timestamptz not null default now()
);

create table if not exists transactions (
    transaction_id bigint generated always as identity primary key,
    customer_id bigint references customers(id),
    amount numeric(10, 2) not null,
    payment_method text,
    status text not null,
    invoice_number text,
    timestamp timestamptz not null default now()
);

-- Row Level Security ---------------------------------------------------
-- FingerPay is a private desktop POS app, not a public web client, so the
-- anon key is only ever used from your own machines. The policies below
-- are permissive (anyone holding the anon key can read/write) which is
-- fine for that trust model, but tighten them if you ever expose this key
-- in a browser context or hand devices to untrusted staff.

alter table users enable row level security;
alter table products enable row level security;
alter table customers enable row level security;
alter table fingerprint_templates enable row level security;
alter table otp_codes enable row level security;
alter table transactions enable row level security;

create policy "fingerpay_app_access" on users for all using (true) with check (true);
create policy "fingerpay_app_access" on products for all using (true) with check (true);
create policy "fingerpay_app_access" on customers for all using (true) with check (true);
create policy "fingerpay_app_access" on fingerprint_templates for all using (true) with check (true);
create policy "fingerpay_app_access" on otp_codes for all using (true) with check (true);
create policy "fingerpay_app_access" on transactions for all using (true) with check (true);
