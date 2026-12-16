import axios, { AxiosError, type AxiosRequestConfig } from "axios";
import type { ApiErrorBody } from "./types";

/**
 * One HTTP client for the whole app.
 * - Auth tokens live in HttpOnly cookies the browser sends automatically; JavaScript never sees them.
 * - The readable csrf_token cookie is echoed in X-CSRF-Token (double-submit CSRF protection).
 * - The selected organization travels in X-Organization-ID; the backend verifies membership.
 * - A 401 triggers one silent refresh, shared by all requests waiting on it, then a retry.
 */
export const api = axios.create({ baseURL: "/api/v1", withCredentials: true, timeout: 60_000 });

const ORG_KEY = "currentOrgId";

export function getCurrentOrgId(): string | null {
  return localStorage.getItem(ORG_KEY);
}

export function setCurrentOrgId(id: string | null): void {
  if (id) localStorage.setItem(ORG_KEY, id);
  else localStorage.removeItem(ORG_KEY);
}

function readCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : null;
}

api.interceptors.request.use((config) => {
  const csrf = readCookie("csrf_token");
  if (csrf) config.headers.set("X-CSRF-Token", csrf);
  const org = getCurrentOrgId();
  if (org && !config.headers.has("X-Organization-ID")) config.headers.set("X-Organization-ID", org);
  return config;
});

let refreshing: Promise<void> | null = null;
let onSessionExpired: (() => void) | null = null;

export function setSessionExpiredHandler(handler: () => void): void {
  onSessionExpired = handler;
}

const NO_REFRESH = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"];

api.interceptors.response.use(undefined, async (error: AxiosError<ApiErrorBody>) => {
  const original = error.config as (AxiosRequestConfig & { _retried?: boolean }) | undefined;
  const status = error.response?.status;
  // No csrf_token cookie means there was never a session here, so a refresh cannot succeed.
  const hadSession = readCookie("csrf_token") !== null;
  if (status !== 401 || !hadSession || !original || original._retried || NO_REFRESH.some((p) => original.url?.startsWith(p))) {
    throw error;
  }
  original._retried = true;
  try {
    refreshing ??= api.post("/auth/refresh").then(() => undefined).finally(() => { refreshing = null; });
    await refreshing;
  } catch {
    onSessionExpired?.();
    throw error;
  }
  return api(original);
});

export function errorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data as ApiErrorBody | undefined;
    if (body?.error?.message) {
      const details = body.error.details;
      if (body.error.code === "validation_error" && Array.isArray(details) && details.length) {
        const first = details[0] as { msg?: string; loc?: unknown[] };
        return `${first.loc?.slice(-1)[0] ?? "Field"}: ${first.msg ?? body.error.message}`;
      }
      return body.error.message;
    }
    if (error.code === "ECONNABORTED") return "The request timed out.";
    if (!error.response) return "Cannot reach the server.";
  }
  return fallback;
}

export function errorCode(error: unknown): string | undefined {
  return axios.isAxiosError(error) ? (error.response?.data as ApiErrorBody | undefined)?.error?.code : undefined;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
