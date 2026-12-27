export type ApiError = { detail?: string | { message?: string; code?: string } };

export class ApiRequestError extends Error {
  constructor(message: string, public status: number, public code?: string) {
    super(message);
    this.name = "ApiRequestError";
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

export async function apiRequest<T>(path: string, token = "", init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE}${path.startsWith("/") ? path : `/${path}`}`, { ...init, headers });
  const payload = response.status === 204 ? undefined : await response.json().catch(() => undefined);
  if (!response.ok) {
    const detail = (payload as ApiError | undefined)?.detail;
    const message = typeof detail === "string" ? detail : detail?.message || `请求失败（HTTP ${response.status}）`;
    throw new ApiRequestError(message, response.status, typeof detail === "object" ? detail?.code : undefined);
  }
  return payload as T;
}

export type PlatformOverview = {
  tenants_total: number; tenants_by_status: Record<string, number>; users_total: number;
  users_active: number; memberships_active: number; devices_active: number;
  payments_pending: number; invoices_open: number;
};
export type TenantSummary = {
  id: string; slug: string; display_name: string; status: string;
  schema_revision?: string | null; last_error?: string | null;
  created_at?: string; updated_at?: string; active_members: number; active_devices: number;
  subscription: null | { id: string; status: string; billing_cycle: string; current_period_start: string; current_period_end: string };
};
export type TenantPage = { items: TenantSummary[]; total: number; limit: number; offset: number };
export type PlatformAuditLog = {
  id: string; actor_user_id: string; tenant_id: string | null; action: string;
  entity_type: string; entity_id: string; previous_state: string | null; new_state: string | null;
  details: Record<string, unknown>; created_at: string;
};
export type AuditPage = { items: PlatformAuditLog[]; total: number; limit: number; offset: number };
