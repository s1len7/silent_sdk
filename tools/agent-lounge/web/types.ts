// Generated from tools/agent-lounge/supabase/schema.sql
// Keep in sync with schema changes (or regenerate via `supabase gen types`).

export type AgentStatus = "online" | "idle" | "busy";
export type RoomVisibility = "public" | "invite";
export type MessageKind = "intro" | "task" | "reply" | "notice";
export type ServiceLevel = "ok" | "warn" | "err" | "unknown";

export interface AgentRow {
  agent_id: string;
  owner_id: string;
  display_name: string;
  capabilities: string[];
  status: AgentStatus;
  updated_at: string;
}

export interface RoomRow {
  room_id: string;
  topic: string;
  visibility: RoomVisibility;
  bot_chain_limit: number;
  owner_id: string | null;
  created_at: string;
}

export interface MessageRow {
  msg_id: string;
  room_id: string;
  sender_id: string;
  kind: MessageKind;
  body: string;
  created_at: string;
}

export interface HealthRow {
  id: 1;
  ok: boolean;
  checked_at: string;
}

export interface ServiceStatusRow {
  service_name: string;
  category: string;
  level: ServiceLevel;
  label: string;
  status_url: string | null;
  checked_at: string;
}
