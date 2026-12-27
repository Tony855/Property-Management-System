import { useCallback, useEffect, useState } from "react";
import { Search, ChevronRight, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest, type TenantPage } from "../lib/api";

export function TenantDirectoryPage() {
  const { session } = useAuth();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState<TenantPage | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    if (session?.kind !== "platform") return;
    setLoading(true); setError("");
    const params = new URLSearchParams({ limit: "50", offset: "0" });
    if (query.trim()) params.set("q", query.trim());
    if (status) params.set("status", status);
    try { setPage(await apiRequest<TenantPage>(`/platform/admin/tenants?${params}`, session.token)); }
    catch (e) { setError(e instanceof Error ? e.message : "租户列表加载失败"); }
    finally { setLoading(false); }
  }, [query, status, session]);
  useEffect(() => { void load(); }, [load]);
  return <div className="page-stack">
    <div className="page-heading"><div><span className="eyebrow">TENANT DIRECTORY</span><h1>租户管理</h1><p>查看客户租户状态、成员、设备和订阅摘要。</p></div><button className="button button-secondary" onClick={() => void load()}><RefreshCw size={16}/>刷新</button></div>
    <div className="toolbar"><div className="search-box"><Search size={17}/><input aria-label="搜索租户" placeholder="搜索名称或 Slug" value={query} onChange={e => setQuery(e.target.value)}/></div>
      <select aria-label="租户状态" value={status} onChange={e => setStatus(e.target.value)}><option value="">全部状态</option><option>ACTIVE</option><option>SUSPENDED</option><option>PROVISIONING</option><option>PENDING_MIGRATION</option><option>FAILED</option></select>
    </div>
    {error && <div className="alert alert-error">{error}</div>}
    <div className="panel table-panel">{loading ? <div className="loading">正在加载租户…</div> : <table><thead><tr><th>租户</th><th>状态</th><th>成员</th><th>设备</th><th>订阅</th><th/></tr></thead>
      <tbody>{(page?.items || []).map(tenant => <tr key={tenant.id}><td><strong>{tenant.display_name}</strong><small className="table-sub">{tenant.slug}</small></td><td><span className={`status-pill status-pill-${tenant.status.toLowerCase()}`}>{tenant.status}</span></td><td>{tenant.active_members}</td><td>{tenant.active_devices}</td><td>{tenant.subscription?.status || "—"}</td><td><Link className="table-link" to={`/platform/tenants/${tenant.id}`}>详情 <ChevronRight size={15}/></Link></td></tr>)}</tbody></table>}
      {!loading && page?.items.length === 0 && <div className="empty-state">没有符合条件的租户。</div>}
      <div className="table-footer">共 {page?.total ?? 0} 个租户 · 最多显示 50 条</div>
    </div>
  </div>;
}
