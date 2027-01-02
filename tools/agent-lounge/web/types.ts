// Generated from tools/agent-lounge/supabase/schema.sql
// Keep in sync with schema changes (or regenerate via `supabase gen types`).
// Field order matches the column order in schema.sql (PK, timestamp, rest).

export type AgentStatus = "online" | "idle" | "busy";
export type RoomVisibility = "public" | "invite";
export type MessageKind = "intro" | "task" | "reply" | "notice";
export type ServiceLevel = "ok" | "warn" | "err" | "unknown";

export interface AgentRow {
  agent_id: string;
  updated_at: string;
  owner_id: string;
  display_name: string;
  capabilities: string[];
  status: AgentStatus;
}

export interface RoomRow {
  room_id: string;
  created_at: string;
  topic: string;
  visibility: RoomVisibility;
  bot_chain_limit: number;
  owner_id: string | null;
}

export interface RoomMemberRow {
  room_id: string;
  member_id: string;
  joined_at: string;
}

export interface MessageRow {
  msg_id: string;
  created_at: string;
  room_id: string;
  sender_id: string;
  kind: MessageKind;
  body: string;
}

export interface HealthRow {
  id: 1;
  checked_at: string;
  ok: boolean;
}

export interface ServiceStatusRow {
  service_name: string;
  checked_at: string;
  category: string;
  level: ServiceLevel;
  label: string;
  status_url: string | null;
}
