import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { apiRequest } from "../lib/api";

type PlatformSession = { kind: "platform"; token: string; expiresIn: number };
type TenantSession = { kind: "tenant"; token: string; expiresIn: number; tenantId: string; tenantSlug: string; role: string };
type Session = PlatformSession | TenantSession;
type AuthContextValue = {
  session: Session | null;
  loginPlatform: (username: string, password: string) => Promise<void>;
  loginTenant: (username: string, password: string, tenantSlug: string) => Promise<void>;
  logout: () => void;
};
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const value = useMemo<AuthContextValue>(() => ({
    session,
    async loginPlatform(username, password) {
      const result = await apiRequest<{ access_token: string; expires_in: number }>(
        "/auth/platform-token", "", { method: "POST", body: JSON.stringify({ username, password }) },
      );
      setSession({ kind: "platform", token: result.access_token, expiresIn: result.expires_in });
    },
    async loginTenant(username, password, tenantSlug) {
      const result = await apiRequest<{ access_token: string; expires_in: number; tenant_id: string; tenant_slug: string; role: string }>(
        "/auth/token", "", { method: "POST", body: JSON.stringify({ username, password, tenant_slug: tenantSlug }) },
      );
      setSession({ kind: "tenant", token: result.access_token, expiresIn: result.expires_in, tenantId: result.tenant_id, tenantSlug: result.tenant_slug, role: result.role });
    },
    logout() { setSession(null); },
  }), [session]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider");
  return value;
}
