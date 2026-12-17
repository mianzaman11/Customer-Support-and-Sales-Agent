export type Role = "owner" | "admin" | "support_agent" | "viewer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_verified: boolean;
  created_at: string;
}

export interface Membership {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  role: Role;
}

export interface MeResponse {
  user: User;
  memberships: Membership[];
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown; request_id?: string };
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  website: string | null;
  created_at: string;
  role?: Role;
}

export interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: Role;
  joined_at: string;
}

export interface Invitation {
  id: string;
  email: string;
  role: Role;
  expires_at: string;
  created_at: string;
}

export interface LeadSettings {
  enabled: boolean;
  warm_threshold: number;
  hot_threshold: number;
  ask_for_contact: boolean;
  weights: Record<string, number>;
}

export interface HandoffSettings {
  enabled: boolean;
  on_customer_request: boolean;
  min_confidence: number;
  max_unanswered_turns: number;
  keywords: string[];
}

export interface Agent {
  id: string;
  name: string;
  description: string | null;
  business_name: string;
  welcome_message: string;
  tone: string;
  languages: string[];
  instructions: string | null;
  knowledge_base_ids: string[];
  lead_settings: LeadSettings;
  handoff_settings: HandoffSettings;
  allowed_origins: string[];
  is_active: boolean;
  public_key: string;
  embed_snippet: string;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeBase {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
}

export type DocumentStatus = "pending" | "processing" | "completed" | "failed";

export interface KbDocument {
  id: string;
  knowledge_base_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: DocumentStatus;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
  processed_at: string | null;
}

export interface SearchHit {
  chunk_id: string;
  document_id: string;
  filename: string;
  content: string;
  similarity: number;
}

export type ConversationStatus = "open" | "pending_handoff" | "human_active" | "resolved" | "closed";
export type MessageRole = "customer" | "ai" | "human" | "system";

export interface Source {
  index: number;
  document_id: string;
  filename: string;
  excerpt: string;
  similarity: number;
}

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  sources?: Source[] | null;
  confidence?: number | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  agent_id: string;
  channel: "dashboard" | "widget";
  status: ConversationStatus;
  ai_enabled: boolean;
  assigned_user_id: string | null;
  handoff_reason: string | null;
  visitor_id: string | null;
  message_count: number;
  last_message_at: string | null;
  created_at: string;
  resolved_at: string | null;
  lead_temperature: string | null;
  last_message_preview: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export interface Note {
  id: string;
  body: string;
  author_id: string | null;
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  status: ConversationStatus;
  ai_enabled: boolean;
  customer_message: ChatMessage;
  reply: ChatMessage | null;
  handoff: boolean;
}

export type LeadTemperature = "cold" | "warm" | "hot";
export type LeadStatus = "new" | "contacted" | "qualified" | "won" | "lost";

export interface Lead {
  id: string;
  conversation_id: string;
  agent_id: string | null;
  name: string | null;
  email: string | null;
  phone: string | null;
  company: string | null;
  product_interest: string | null;
  score: number;
  temperature: LeadTemperature;
  status: LeadStatus;
  score_breakdown: { signal: string; points: number; detail: string }[];
  signals: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface LeadDetail extends Lead {
  notes: Note[];
}

export interface Job {
  id: string;
  kind: string;
  status: "pending" | "running" | "completed" | "failed";
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  download_url: string | null;
}

export interface Overview {
  range: { from: string; to: string };
  conversations: {
    total: number; active: number; resolved: number; closed: number; pending_handoff: number;
    escalated: number; handoff_rate: number;
  };
  leads: { total: number; qualified: number; hot: number; average_score: number; conversion_rate: number };
  ai: {
    replies: number; customer_messages: number; human_replies: number; avg_latency_ms: number;
    avg_confidence: number; low_confidence_replies: number; prompt_tokens: number; completion_tokens: number;
    cost_usd: number | null; error_rate: number;
  };
  usage: {
    plan: string; conversations_this_month: number; conversations_limit: number | null;
    ai_messages_this_month: number; ai_messages_limit: number | null;
  };
  recent_activity: {
    conversation_id: string; status: ConversationStatus; channel: string; last_message_at: string;
    lead_temperature: string | null;
  }[];
}

export interface SeriesPoint {
  day: string;
  conversations: number;
  handoffs: number;
  leads: number;
  ai_messages: number;
}

export interface LeadAnalytics {
  by_temperature: Record<LeadTemperature, number>;
  by_status: Record<LeadStatus, number>;
  daily: { day: string; leads: number; hot: number }[];
}

export interface PlanLimits {
  agents: number | null;
  monthly_conversations: number | null;
  documents: number | null;
  storage_mb: number | null;
  team_members: number | null;
  monthly_ai_messages: number | null;
}

export interface Plan {
  code: "free" | "starter" | "professional" | "business";
  name: string;
  price_usd_month: number;
  description: string;
  limits: PlanLimits;
}

export interface Subscription {
  plan: Plan;
  status: "active" | "trialing" | "past_due" | "canceled";
  provider: string;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  usage: {
    agents: number; documents: number; storage_bytes: number; team_members: number;
    conversations_this_month: number; ai_messages_this_month: number;
  };
}
