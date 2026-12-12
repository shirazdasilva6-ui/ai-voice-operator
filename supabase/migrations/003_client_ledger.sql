-- Haygon & Co. concierge: a private record of every guest, kept for the house alone.

create table if not exists clients (
  id uuid primary key default gen_random_uuid(),
  guest_key text unique not null,            -- channel-scoped id: "web:<uuid>", "wa:+44...", "voice:+44..."
  name text,
  email text,
  phone text,
  home_city text,
  languages text,
  tier text not null default 'new' check (tier in ('new', 'repeat', 'vip')),
  party text,                                -- who travels with them, in the guest's words
  broker text,
  notes text,                                -- staff-only notes, never shown to the model
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists client_preferences (
  id bigserial primary key,
  client_id uuid not null references clients(id) on delete cascade,
  text text not null,
  source text not null default 'concierge' check (source in ('concierge', 'staff')),
  created_at timestamptz not null default now()
);
-- The model may repeat a preference it already saved; store each one once.
create unique index if not exists client_preferences_unique on client_preferences (client_id, lower(text));

-- The guest's current enquiry. One per client; a new request overwrites the previous one.
create table if not exists enquiries (
  id uuid primary key default gen_random_uuid(),
  client_id uuid unique not null references clients(id) on delete cascade,
  sector text,
  destination text,
  dates text,
  guests int,
  budget_eur int,
  wishes text,
  score int,
  status text not null default 'needs_info'
    check (status in ('needs_info', 'qualified', 'below_minimum', 'handed_over')),
  handed_to text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists clients_updated_idx on clients (updated_at desc);
