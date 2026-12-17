import { api, newIdempotencyKey } from "./client";
import type {
  Agent, ChatResponse, Conversation, ConversationDetail, Invitation, Job, KbDocument, KnowledgeBase, Lead,
  LeadAnalytics, LeadDetail, Member, MeResponse, Note, Organization, Overview, Page, Plan, SearchHit, SeriesPoint,
  Subscription, ChatMessage,
} from "./types";

type Params = Record<string, string | number | boolean | undefined | null>;

function clean(params: Params): Params {
  return Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
}

export const authApi = {
  me: () => api.get<MeResponse>("/auth/me").then((r) => r.data),
  login: (email: string, password: string) =>
    api.post<MeResponse>("/auth/login", { email, password }).then((r) => r.data),
  register: (body: { email: string; password: string; full_name: string; organization_name: string }) =>
    api.post<MeResponse>("/auth/register", body).then((r) => r.data),
  logout: () => api.post("/auth/logout"),
  forgot: (email: string) => api.post("/auth/forgot-password", { email }),
  reset: (token: string, new_password: string) => api.post("/auth/reset-password", { token, new_password }),
  verify: (token: string) => api.post("/auth/verify-email", { token }),
  resendVerification: () => api.post("/auth/resend-verification"),
  changePassword: (current_password: string, new_password: string) =>
    api.post("/auth/change-password", { current_password, new_password }),
};

export const orgApi = {
  list: () => api.get<Organization[]>("/organizations").then((r) => r.data),
  create: (name: string) => api.post<Organization>("/organizations", { name }).then((r) => r.data),
  get: (id: string) => api.get<Organization>(`/organizations/${id}`).then((r) => r.data),
  update: (id: string, body: { name?: string; website?: string | null }) =>
    api.patch<Organization>(`/organizations/${id}`, body).then((r) => r.data),
  members: (id: string) => api.get<Member[]>(`/organizations/${id}/members`).then((r) => r.data),
  updateMember: (id: string, memberId: string, role: string) =>
    api.patch<Member>(`/organizations/${id}/members/${memberId}`, { role }).then((r) => r.data),
  removeMember: (id: string, memberId: string) => api.delete(`/organizations/${id}/members/${memberId}`),
  invitations: (id: string) => api.get<Invitation[]>(`/organizations/${id}/invitations`).then((r) => r.data),
  invite: (id: string, email: string, role: string) =>
    api.post<Invitation>(`/organizations/${id}/invitations`, { email, role }).then((r) => r.data),
  revokeInvitation: (id: string, invitationId: string) => api.delete(`/organizations/${id}/invitations/${invitationId}`),
  acceptInvitation: (token: string) =>
    api.post<Organization>("/organizations/invitations/accept", { token }).then((r) => r.data),
};

export const agentApi = {
  list: () => api.get<Agent[]>("/agents").then((r) => r.data),
  get: (id: string) => api.get<Agent>(`/agents/${id}`).then((r) => r.data),
  create: (body: Partial<Agent>) => api.post<Agent>("/agents", body).then((r) => r.data),
  update: (id: string, body: Partial<Agent>) => api.patch<Agent>(`/agents/${id}`, body).then((r) => r.data),
  remove: (id: string) => api.delete(`/agents/${id}`),
  rotateKey: (id: string) => api.post<Agent>(`/agents/${id}/rotate-key`).then((r) => r.data),
};

export const kbApi = {
  bases: () => api.get<KnowledgeBase[]>("/knowledge/bases").then((r) => r.data),
  createBase: (name: string, description?: string) =>
    api.post<KnowledgeBase>("/knowledge/bases", { name, description }).then((r) => r.data),
  deleteBase: (id: string) => api.delete(`/knowledge/bases/${id}`),
  documents: (params: Params) =>
    api.get<Page<KbDocument>>("/knowledge/documents", { params: clean(params) }).then((r) => r.data),
  upload: (knowledgeBaseId: string, file: File, onProgress?: (pct: number) => void) => {
    const form = new FormData();
    form.append("knowledge_base_id", knowledgeBaseId);
    form.append("file", file);
    return api.post<KbDocument>("/knowledge/documents", form, {
      onUploadProgress: (e) => onProgress?.(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
    }).then((r) => r.data);
  },
  remove: (id: string) => api.delete(`/knowledge/documents/${id}`),
  reprocess: (id: string) => api.post<KbDocument>(`/knowledge/documents/${id}/reprocess`).then((r) => r.data),
  search: (query: string) => api.post<SearchHit[]>("/knowledge/search", { query, top_k: 5 }).then((r) => r.data),
};

export const chatApi = {
  send: (agentId: string, content: string, conversationId?: string | null) =>
    api.post<ChatResponse>("/chat/messages", { agent_id: agentId, content, conversation_id: conversationId ?? null },
      { headers: { "Idempotency-Key": newIdempotencyKey() } }).then((r) => r.data),
};

export const conversationApi = {
  list: (params: Params) =>
    api.get<Page<Conversation>>("/conversations", { params: clean(params) }).then((r) => r.data),
  get: (id: string) => api.get<ConversationDetail>(`/conversations/${id}`).then((r) => r.data),
  action: (id: string, action: "take-over" | "resolve" | "reactivate-ai" | "close") =>
    api.post<Conversation>(`/conversations/${id}/${action}`).then((r) => r.data),
  handoff: (id: string, reason?: string) =>
    api.post<Conversation>(`/conversations/${id}/handoff`, { reason }).then((r) => r.data),
  assign: (id: string, userId: string | null) =>
    api.post<Conversation>(`/conversations/${id}/assign`, { user_id: userId }).then((r) => r.data),
  reply: (id: string, content: string) =>
    api.post<ChatMessage>(`/conversations/${id}/messages`, { content }).then((r) => r.data),
  notes: (id: string) => api.get<Note[]>(`/conversations/${id}/notes`).then((r) => r.data),
  addNote: (id: string, body: string) => api.post<Note>(`/conversations/${id}/notes`, { body }).then((r) => r.data),
};

export const leadApi = {
  list: (params: Params) => api.get<Page<Lead>>("/leads", { params: clean(params) }).then((r) => r.data),
  get: (id: string) => api.get<LeadDetail>(`/leads/${id}`).then((r) => r.data),
  update: (id: string, body: Partial<Lead>) => api.patch<Lead>(`/leads/${id}`, body).then((r) => r.data),
  addNote: (id: string, body: string) => api.post<Note>(`/leads/${id}/notes`, { body }).then((r) => r.data),
  startExport: (filters: Params) => api.post<Job>("/leads/exports", clean(filters)).then((r) => r.data),
  job: (id: string) => api.get<Job>(`/jobs/${id}`).then((r) => r.data),
  download: async (url: string) => {
    const resp = await api.get<Blob>(url.replace(/^\/api\/v1/, ""), { responseType: "blob" });
    return resp.data;
  },
};

export const analyticsApi = {
  overview: (params: Params = {}) => api.get<Overview>("/analytics/overview", { params: clean(params) }).then((r) => r.data),
  series: (params: Params = {}) =>
    api.get<{ points: SeriesPoint[] }>("/analytics/conversations", { params: clean(params) }).then((r) => r.data.points),
  leads: (params: Params = {}) => api.get<LeadAnalytics>("/analytics/leads", { params: clean(params) }).then((r) => r.data),
};

export const billingApi = {
  plans: () => api.get<Plan[]>("/billing/plans").then((r) => r.data),
  subscription: () => api.get<Subscription>("/billing/subscription").then((r) => r.data),
  checkout: (plan: string) =>
    api.post<{ checkout_url: string; session_id: string }>("/billing/checkout", { plan },
      { headers: { "Idempotency-Key": newIdempotencyKey() } }).then((r) => r.data),
  cancel: () => api.post("/billing/cancel"),
  completeTestCheckout: (session_id: string, plan: string) =>
    api.post<{ message: string }>("/billing/test/complete-checkout", { session_id, plan }).then((r) => r.data),
};
