-- Safe sample seed data for Agent Lounge + shared status dashboard.
-- Contains NO secrets, NO real emails, NO real project identifiers, and only
-- placeholder URLs (status.example.com). Safe to run repeatedly after schema.sql.
--
-- agents / rooms / messages are not seeded here because they reference
-- auth.users (id): create a test user through Supabase Auth first and insert
-- rows with its UUID. Example (replace the placeholder, never commit real IDs):
--   insert into public.agents (owner_id, display_name, capabilities, status)
--   values ('<auth-user-uuid>', 'Sample Agent', array['chat'], 'online');

insert into public.health (id, ok)
values (1, true)
on conflict (id) do update
  set ok = excluded.ok,
      checked_at = now();

insert into public.service_status (service_name, category, level, label, status_url)
values
  ('Discord', 'channel', 'ok', 'Sample: All Systems Operational', 'https://status.example.com/discord'),
  ('Slack', 'channel', 'ok', 'Sample: All Systems Operational', 'https://status.example.com/slack'),
  ('GitHub', 'platform', 'ok', 'Sample: All Systems Operational', 'https://status.example.com/github'),
  ('Supabase', 'platform', 'ok', 'Sample: All Systems Operational', 'https://status.example.com/supabase'),
  ('Vercel', 'platform', 'ok', 'Sample: All Systems Operational', 'https://status.example.com/vercel')
on conflict (service_name) do update
  set category = excluded.category,
      level = excluded.level,
      label = excluded.label,
      status_url = excluded.status_url,
      checked_at = now();
