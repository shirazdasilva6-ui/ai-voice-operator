-- Many houses on one system. Each house sees only its own guests.

create table if not exists houses (
  id uuid primary key default gen_random_uuid(),
  slug text unique not null,
  name text not null,
  widget_key text unique not null,                 -- public: goes in the website snippet
  staff_token_hash text not null default '',       -- sha256 of the staff access key; '' = no staff login yet
  accent text not null default '#1f3a2e',
  greeting text,
  min_budget_eur int not null default 20000,
  allowed_origins text[] not null default '{}',     -- websites allowed to embed the widget; empty = any
  notify_email text,                                -- hand-overs are emailed here
  timezone text not null default 'Europe/London',  -- for broker calendar holds
  -- WhatsApp: one Twilio subaccount per house (Meta allows one WABA per Twilio account)
  twilio_subaccount_sid text,
  twilio_subaccount_token_enc text,
  whatsapp_number text unique,
  whatsapp_waba_id text,
  whatsapp_sender_sid text,
  whatsapp_status text not null default 'not_connected',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- OAuth connections (HubSpot, Google). Tokens are encrypted by the API before they reach the database.
create table if not exists house_connections (
  house_id uuid not null references houses(id) on delete cascade,
  provider text not null check (provider in ('hubspot', 'google')),
  access_token_enc text not null,
  refresh_token_enc text,
  expires_at timestamptz,
  account_label text,
  connected_at timestamptz not null default now(),
  primary key (house_id, provider)
);

alter table clients add column if not exists house_id uuid references houses(id) on delete cascade;
alter table enquiries add column if not exists broker_synced_at timestamptz;

-- Guests created before houses existed belong to a default house.
insert into houses (slug, name, widget_key)
select 'default', 'Haygon & Co.', replace(gen_random_uuid()::text, '-', '')
where exists (select 1 from clients where house_id is null)
on conflict (slug) do nothing;
update clients set house_id = (select id from houses where slug = 'default') where house_id is null;
alter table clients alter column house_id set not null;

create index if not exists clients_house_updated_idx on clients (house_id, updated_at desc);
