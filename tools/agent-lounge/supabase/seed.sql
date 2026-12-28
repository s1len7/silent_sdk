-- Safe sample seed data for Agent Lounge + shared status dashboard.
-- Contains NO secrets, NO real emails, and NO real project identifiers.
-- Safe to run repeatedly in Supabase SQL Editor.

insert into public.health (id, ok)
values (1, true)
on conflict (id) do update
  set ok = excluded.ok,
      checked_at = now();

insert into public.service_status (service_name, category, level, label, status_url)
values
  ('Discord', 'channel', 'ok', 'Sample: All Systems Operational', 'https://discordstatus.com/'),
  ('Slack', 'channel', 'ok', 'Sample: All Systems Operational', 'https://slack-status.com/'),
  ('GitHub', 'platform', 'ok', 'Sample: All Systems Operational', 'https://www.githubstatus.com/'),
  ('Supabase', 'platform', 'ok', 'Sample: All Systems Operational', 'https://status.supabase.com/'),
  ('Vercel', 'platform', 'ok', 'Sample: All Systems Operational', 'https://www.vercel-status.com/')
on conflict (service_name) do update
  set category = excluded.category,
      level = excluded.level,
      label = excluded.label,
      status_url = excluded.status_url,
      checked_at = now();
