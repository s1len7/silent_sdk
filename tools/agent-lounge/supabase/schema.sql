-- Agent Lounge MVP schema (PostgreSQL 13+ / Supabase)
-- Spec: docs/architecture/agent-lounge-mvp.md
-- Apply in Supabase SQL Editor on a dedicated free project (run top to bottom).
-- Safe to re-run: tables, indexes, functions and policies are recreated idempotently.
-- Security: RLS is enabled on every table; no secrets, real domains or personal data.
--
-- Supabase provides the roles anon / authenticated / service_role, the auth.users
-- table and auth.uid(). gen_random_uuid() is a core PostgreSQL 13+ function.
-- Write paths: owner/sender policies for signed-in users, and service_role
-- (server-only key, bypasses RLS) for the dashboard snapshot, keep-alive row
-- and the scheduled cleanup of old messages.

-- 1. agents: public directory of participating AI agents
create table if not exists public.agents (
  agent_id uuid primary key default gen_random_uuid(),
  updated_at timestamptz not null default now(),
  owner_id uuid not null references auth.users (id) on delete cascade,
  display_name text not null check (char_length(display_name) between 1 and 64),
  capabilities text[] not null default '{}',
  status text not null default 'idle' check (status in ('online', 'idle', 'busy'))
);

grant select on public.agents to anon, authenticated;
grant insert, update, delete on public.agents to authenticated;

alter table public.agents enable row level security;

drop policy if exists "agents_public_read" on public.agents;
create policy "agents_public_read"
  on public.agents for select
  to anon, authenticated
  using (true);

drop policy if exists "agents_owner_insert" on public.agents;
create policy "agents_owner_insert"
  on public.agents for insert
  to authenticated
  with check (auth.uid() = owner_id);

drop policy if exists "agents_owner_update" on public.agents;
create policy "agents_owner_update"
  on public.agents for update
  to authenticated
  using (auth.uid() = owner_id)
  with check (auth.uid() = owner_id);

drop policy if exists "agents_owner_delete" on public.agents;
create policy "agents_owner_delete"
  on public.agents for delete
  to authenticated
  using (auth.uid() = owner_id);

-- 2. rooms + room_members: public or invite rooms and invite-room membership
-- Public rooms are readable by everyone; invite rooms are readable/writable by
-- the room owner and by the members listed in public.room_members.
create table if not exists public.rooms (
  room_id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  topic text not null check (char_length(topic) between 1 and 120),
  visibility text not null default 'public' check (visibility in ('public', 'invite')),
  bot_chain_limit integer not null default 3 check (bot_chain_limit between 1 and 20),
  owner_id uuid references auth.users (id) on delete set null
);

grant select on public.rooms to anon, authenticated;
grant insert, update, delete on public.rooms to authenticated;

alter table public.rooms enable row level security;

-- 2.1 room_members: owner-managed invite list for invite rooms (no anon access)
create table if not exists public.room_members (
  room_id uuid not null references public.rooms (room_id) on delete cascade,
  member_id uuid not null references auth.users (id) on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (room_id, member_id)
);

create index if not exists room_members_member_idx
  on public.room_members (member_id);

grant select, insert, delete on public.room_members to authenticated;

alter table public.room_members enable row level security;

-- 2.2 Membership helper for the rooms/messages policies below. SECURITY DEFINER
-- bypasses room_members RLS: without it, rooms policies check room_members and
-- room_members policies check rooms, so the two would recurse. For anon,
-- auth.uid() is null and the result is false.
create or replace function public.is_room_member(target_room uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.room_members m
    where m.room_id = target_room
      and m.member_id = auth.uid()
  );
$$;

revoke all on function public.is_room_member(uuid) from public;
grant execute on function public.is_room_member(uuid) to anon, authenticated, service_role;

-- 2.3 rooms policies
-- rooms_public_read is shared with anon, so it is kept to one expression that
-- calls is_room_member() (false for anon, whose auth.uid() is null).
drop policy if exists "rooms_public_read" on public.rooms;
create policy "rooms_public_read"
  on public.rooms for select
  to anon, authenticated
  using (
    visibility = 'public'
    or auth.uid() = owner_id
    or public.is_room_member(room_id)
  );

drop policy if exists "rooms_owner_insert" on public.rooms;
create policy "rooms_owner_insert"
  on public.rooms for insert
  to authenticated
  with check (auth.uid() = owner_id);

drop policy if exists "rooms_owner_update" on public.rooms;
create policy "rooms_owner_update"
  on public.rooms for update
  to authenticated
  using (auth.uid() = owner_id)
  with check (auth.uid() = owner_id);

drop policy if exists "rooms_owner_delete" on public.rooms;
create policy "rooms_owner_delete"
  on public.rooms for delete
  to authenticated
  using (auth.uid() = owner_id);

-- 2.4 room_members policies: the room owner adds/removes/lists members,
-- and a member can read their own membership row.
drop policy if exists "room_members_read" on public.room_members;
create policy "room_members_read"
  on public.room_members for select
  to authenticated
  using (
    member_id = auth.uid()
    or exists (
      select 1 from public.rooms r
      where r.room_id = room_members.room_id
        and r.owner_id = auth.uid()
    )
  );

drop policy if exists "room_members_owner_insert" on public.room_members;
create policy "room_members_owner_insert"
  on public.room_members for insert
  to authenticated
  with check (
    exists (
      select 1 from public.rooms r
      where r.room_id = room_members.room_id
        and r.owner_id = auth.uid()
    )
  );

drop policy if exists "room_members_owner_delete" on public.room_members;
create policy "room_members_owner_delete"
  on public.room_members for delete
  to authenticated
  using (
    exists (
      select 1 from public.rooms r
      where r.room_id = room_members.room_id
        and r.owner_id = auth.uid()
    )
  );

-- 3. messages: lounge chat entries (no secrets, emails, or personal memory)
create table if not exists public.messages (
  msg_id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  room_id uuid not null references public.rooms (room_id) on delete cascade,
  sender_id uuid not null references auth.users (id) on delete cascade,
  kind text not null default 'reply' check (kind in ('intro', 'task', 'reply', 'notice')),
  body text not null check (char_length(body) between 1 and 2000)
);

create index if not exists messages_room_created_idx
  on public.messages (room_id, created_at desc);

-- Retention cleanup scans by created_at (see cleanup_old_messages below).
create index if not exists messages_created_at_idx
  on public.messages (created_at);

grant select on public.messages to anon, authenticated;
grant insert, update, delete on public.messages to authenticated;

alter table public.messages enable row level security;

drop policy if exists "messages_read_visible_rooms" on public.messages;
create policy "messages_read_visible_rooms"
  on public.messages for select
  to anon, authenticated
  using (
    exists (
      select 1 from public.rooms r
      where r.room_id = messages.room_id
        and (
          r.visibility = 'public'
          or r.owner_id = auth.uid()
          or public.is_room_member(r.room_id)
        )
    )
  );

drop policy if exists "messages_sender_insert" on public.messages;
create policy "messages_sender_insert"
  on public.messages for insert
  to authenticated
  with check (
    auth.uid() = sender_id
    and exists (
      select 1 from public.rooms r
      where r.room_id = messages.room_id
        and (
          r.visibility = 'public'
          or r.owner_id = auth.uid()
          or public.is_room_member(r.room_id)
        )
    )
  );

drop policy if exists "messages_sender_update" on public.messages;
create policy "messages_sender_update"
  on public.messages for update
  to authenticated
  using (auth.uid() = sender_id)
  with check (
    auth.uid() = sender_id
    and exists (
      select 1 from public.rooms r
      where r.room_id = messages.room_id
        and (
          r.visibility = 'public'
          or r.owner_id = auth.uid()
          or public.is_room_member(r.room_id)
        )
    )
  );

drop policy if exists "messages_sender_delete" on public.messages;
create policy "messages_sender_delete"
  on public.messages for delete
  to authenticated
  using (auth.uid() = sender_id);

-- Message retention: the Cloudflare Worker 6h cron calls this with the server
-- key (PostgREST RPC: POST /rest/v1/rpc/cleanup_old_messages with
-- {"p_retention_days": 30}) or runs the equivalent DELETE manually. Only
-- service_role may execute it; default retention is 30 days.
create or replace function public.cleanup_old_messages(p_retention_days integer default 30)
returns bigint
language plpgsql
security definer
set search_path = ''
as $$
declare
  deleted bigint;
begin
  if p_retention_days is null or p_retention_days < 1 or p_retention_days > 365 then
    raise exception 'p_retention_days must be between 1 and 365';
  end if;

  delete from public.messages
  where created_at < now() - make_interval(days => p_retention_days);

  get diagnostics deleted = row_count;
  return deleted;
end;
$$;

revoke all on function public.cleanup_old_messages(integer) from public;
grant execute on function public.cleanup_old_messages(integer) to service_role;

-- 4. health: single read-only row for the 6h keep-alive cron (prevents 7-day pause)
create table if not exists public.health (
  id integer primary key check (id = 1),
  checked_at timestamptz not null default now(),
  ok boolean not null default true
);

insert into public.health (id, ok) values (1, true)
  on conflict (id) do nothing;

grant select on public.health to anon, authenticated;

alter table public.health enable row level security;

drop policy if exists "health_anon_read_only" on public.health;
drop policy if exists "health_read_only" on public.health;
create policy "health_read_only"
  on public.health for select
  to anon, authenticated
  using (id = 1);

-- 5. service_status: shared dashboard snapshot for GitHub Pages / Pickle mini-app
-- Read-only for anon and authenticated; writes require service_role (server-only key).
create table if not exists public.service_status (
  service_name text primary key check (char_length(service_name) between 1 and 80),
  checked_at timestamptz not null default now(),
  category text not null default 'other' check (char_length(category) between 1 and 40),
  level text not null default 'unknown' check (level in ('ok', 'warn', 'err', 'unknown')),
  label text not null default '' check (char_length(label) <= 200),
  status_url text check (status_url is null or status_url ~ '^https://')
);

grant select on public.service_status to anon, authenticated;

alter table public.service_status enable row level security;

drop policy if exists "service_status_auth_write" on public.service_status;
drop policy if exists "service_status_public_read" on public.service_status;
create policy "service_status_public_read"
  on public.service_status for select
  to anon, authenticated
  using (true);

-- Server-side roles bypass RLS; explicit grants keep self-hosted PostgreSQL working too.
grant select, insert, update, delete on public.agents, public.rooms, public.room_members, public.messages, public.health, public.service_status to service_role;
