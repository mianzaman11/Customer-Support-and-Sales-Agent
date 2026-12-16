import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { getCurrentOrgId, setCurrentOrgId, setSessionExpiredHandler } from "../api/client";
import { authApi } from "../api/endpoints";
import type { Membership, MeResponse, Role, User } from "../api/types";

interface AuthState {
  user: User | null;
  memberships: Membership[];
  currentOrg: Membership | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (body: { email: string; password: string; full_name: string; organization_name: string }) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  switchOrg: (orgId: string) => void;
  can: (minRole: Role) => boolean;
}

const RANK: Record<Role, number> = { viewer: 0, support_agent: 1, admin: 2, owner: 3 };
const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [orgId, setOrgId] = useState<string | null>(getCurrentOrgId());
  const [loading, setLoading] = useState(true);

  const apply = useCallback((data: MeResponse | null) => {
    setMe(data);
    if (!data) return;
    const ids = data.memberships.map((m) => m.organization_id);
    const stored = getCurrentOrgId();
    const next = stored && ids.includes(stored) ? stored : ids[0] ?? null;
    setCurrentOrgId(next);
    setOrgId(next);
  }, []);

  const refresh = useCallback(async () => {
    try {
      apply(await authApi.me());
    } catch {
      apply(null);
    }
  }, [apply]);

  useEffect(() => {
    setSessionExpiredHandler(() => setMe(null));
    void refresh().finally(() => setLoading(false));
  }, [refresh]);

  const value = useMemo<AuthState>(() => {
    const currentOrg = me?.memberships.find((m) => m.organization_id === orgId) ?? null;
    return {
      user: me?.user ?? null,
      memberships: me?.memberships ?? [],
      currentOrg,
      loading,
      login: async (email, password) => apply(await authApi.login(email, password)),
      register: async (body) => apply(await authApi.register(body)),
      logout: async () => {
        try { await authApi.logout(); } finally { setCurrentOrgId(null); setMe(null); }
      },
      refresh,
      switchOrg: (id) => { setCurrentOrgId(id); setOrgId(id); },
      can: (minRole) => (currentOrg ? RANK[currentOrg.role] >= RANK[minRole] : false),
    };
  }, [me, orgId, loading, apply, refresh]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
