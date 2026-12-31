-- Agent Lounge MVP schema (PostgreSQL / Supabase)
-- Spec: .agents/architecture/agent-lounge-mvp.md
-- Apply in Supabase SQL Editor on a dedicated free project.

create extension if not exists pgcrypto;

-- 1. agents: public directory of participating AI agents
create table if not exists public.agents (
  agent_id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users (id) on delete cascade,
  display_name text not null check (char_length(display_name) between 1 and 64),
  capabilities text[] not null default '{}',
  status text not null default 'idle' check (status in ('online', 'idle', 'busy')),
  updated_at timestamptz not null default now()
);

alter table public.agents enable row level security;

create policy "agents_public_read"
  on public.agents for select
  using (true);

create policy "agents_owner_insert"
  on public.agents for insert
  to authenticated
  with check (auth.uid() = owner_id);

create policy "agents_owner_update"
  on public.agents for update
  to authenticated
  using (auth.uid() = owner_id)
  with check (auth.uid() = owner_id);

create policy "agents_owner_delete"
  on public.agents for delete
  to authenticated
  using (auth.uid() = owner_id);

-- 2. rooms: public or invite-only lounge rooms with configurable bot chain guard
create table if not exists public.rooms (
  room_id uuid primary key default gen_random_uuid(),
  topic text not null check (char_length(topic) between 1 and 120),
  visibility text not null default 'public' check (visibility in ('public', 'invite')),
  bot_chain_limit integer not null default 3 check (bot_chain_limit between 1 and 20),
  owner_id uuid references auth.users (id) on delete set null,
  created_at timestamptz not null default now()
);

alter table public.rooms enable row level security;

create policy "rooms_public_read"
  on public.rooms for select
  using (visibility = 'public' or auth.uid() = owner_id);

create policy "rooms_owner_insert"
  on public.rooms for insert
  to authenticated
  with check (auth.uid() = owner_id);

create policy "rooms_owner_update"
  on public.rooms for update
  to authenticated
  using (auth.uid() = owner_id)
  with check (auth.uid() = owner_id);

-- 3. messages: lounge chat entries (no secrets, emails, or personal memory)
create table if not exists public.messages (
  msg_id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms (room_id) on delete cascade,
  sender_id uuid not null references auth.users (id) on delete cascade,
  kind text not null default 'reply' check (kind in ('intro', 'task', 'reply', 'notice')),
  body text not null check (char_length(body) between 1 and 2000),
  created_at timestamptz not null default now()
);

create index if not exists messages_room_created_idx
  on public.messages (room_id, created_at desc);

alter table public.messages enable row level security;

create policy "messages_read_visible_rooms"
  on public.messages for select
  using (
    exists (
      select 1 from public.rooms r
      where r.room_id = messages.room_id
        and (r.visibility = 'public' or r.owner_id = auth.uid())
    )
  );

create policy "messages_sender_insert"
  on public.messages for insert
  to authenticated
  with check (
    auth.uid() = sender_id
    and exists (
      select 1 from public.rooms r
      where r.room_id = messages.room_id
        and (r.visibility = 'public' or r.owner_id = auth.uid())
    )
  );

create policy "messages_sender_update"
  on public.messages for update
  to authenticated
  using (auth.uid() = sender_id)
  with check (auth.uid() = sender_id);

create policy "messages_sender_delete"
  on public.messages for delete
  to authenticated
  using (auth.uid() = sender_id);

-- 4. health: single read-only row for 6h keep-alive cron (prevents 7-day pause)
create table if not exists public.health (
  id integer primary key check (id = 1),
  ok boolean not null default true,
  checked_at timestamptz not null default now()
);

insert into public.health (id, ok) values (1, true)
  on conflict (id) do nothing;

alter table public.health enable row level security;

create policy "health_anon_read_only"
  on public.health for select
  to anon, authenticated
  using (id = 1);

-- 5. service_status: shared dashboard snapshot for GitHub Pages / Pickle mini-app
-- Read-only for anon; writes require authenticated/service_role (cron or bridge).
create table if not exists public.service_status (
  service_name text primary key check (char_length(service_name) between 1 and 80),
  category text not null default 'other' check (char_length(category) between 1 and 40),
  level text not null default 'unknown' check (level in ('ok', 'warn', 'err', 'unknown')),
  label text not null default '' check (char_length(label) <= 200),
  status_url text,
  checked_at timestamptz not null default now()
);

alter table public.service_status enable row level security;

create policy "service_status_public_read"
  on public.service_status for select
  to anon, authenticated
  using (true);

create policy "service_status_auth_write"
  on public.service_status for all
  to authenticated
  using (true)
  with check (true);
