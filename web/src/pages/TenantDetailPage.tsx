import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, ShieldAlert } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest, type PlatformAuditLog, type TenantSummary } from "../lib/api";

export function TenantDetailPage() {
  const { tenantId = "" } = useParams();
  const { session } = useAuth();
  const [tenant, setTenant] = useState<TenantSummary | null>(null);
  const [logs, setLogs] = useState<PlatformAuditLog[]>([]);
  const [reason, setReason] = useState("");
  const [targetStatus, setTargetStatus] = useState<"ACTIVE" | "SUSPENDED" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (session?.kind !== "platform") return;
    const [detail, audit] = await Promise.all([
      apiRequest<TenantSummary>(`/platform/admin/tenants/${encodeURIComponent(tenantId)}`, session.token),
      apiRequest<{ items: PlatformAuditLog[] }>(`/platform/admin/audit-logs?tenant_id=${encodeURIComponent(tenantId)}&limit=20`, session.token),
    ]);
    setTenant(detail); setLogs(audit.items);
  }, [tenantId, session]);
  useEffect(() => { void load().catch(e => setError(e instanceof Error ? e.message : "租户详情加载失败")); }, [load]);
  async function changeStatus() {
    if (session?.kind !== "platform" || !targetStatus || reason.trim().length < 3) return;
    setBusy(true); setError("");
    try {
      await apiRequest(`/platform/admin/tenants/${encodeURIComponent(tenantId)}/status`, session.token, {
        method: "PATCH", body: JSON.stringify({ status: targetStatus, reason: reason.trim() }),
      });
      setTargetStatus(null); setReason(""); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "状态变更失败"); }
    finally { setBusy(false); }
  }
  if (!tenant) return <div className="page-stack"><Link to="/platform/tenants" className="back-link"><ArrowLeft size={16}/>返回租户列表</Link>{error ? <div className="alert alert-error">{error}</div> : <div className="loading">正在加载…</div>}</div>;
  const canSuspend = tenant.status === "ACTIVE";
  const canActivate = tenant.status === "SUSPENDED" && ["TRIAL", "ACTIVE", "GRACE_PERIOD"].includes(tenant.subscription?.status || "");
  return <div className="page-stack">
    <Link to="/platform/tenants" className="back-link"><ArrowLeft size={16}/>返回租户列表</Link>
    <div className="page-heading"><div><span className="eyebrow">TENANT DETAIL</span><h1>{tenant.display_name}</h1><p>{tenant.slug} · {tenant.id}</p></div><span className={`status-pill status-pill-${tenant.status.toLowerCase()}`}>{tenant.status}</span></div>
    {error && <div className="alert alert-error">{error}</div>}
    <div className="content-grid">
      <article className="panel"><h2>租户信息</h2><div className="detail-grid"><div><small>成员数</small><strong>{tenant.active_members}</strong></div><div><small>活跃设备</small><strong>{tenant.active_devices}</strong></div><div><small>订阅状态</small><strong>{tenant.subscription?.status || "无订阅"}</strong></div><div><small>迁移版本</small><strong>{tenant.schema_revision || "未记录"}</strong></div></div>{tenant.last_error && <div className="alert alert-error">{tenant.last_error}</div>}</article>
      <article className="panel"><div className="panel-heading"><h2>受控状态操作</h2><ShieldAlert size={18}/></div><p className="muted">暂停/恢复会写入平台不可变审计日志。恢复租户要求存在有效订阅。</p>{canSuspend && <button className="button button-danger" onClick={() => setTargetStatus("SUSPENDED")}>暂停租户</button>}{canActivate && <button className="button button-primary" onClick={() => setTargetStatus("ACTIVE")}>恢复租户</button>}{!canSuspend && !canActivate && <p className="muted">当前状态不允许通过控制台切换。</p>}</article>
    </div>
    {targetStatus && <div className="confirm-panel"><h3>确认{targetStatus === "SUSPENDED" ? "暂停" : "恢复"}租户</h3><p>请填写操作原因（至少 3 个字符）。此操作会写入审计记录。</p><textarea value={reason} onChange={e => setReason(e.target.value)} rows={3} placeholder="输入经过核实的操作原因"/><div className="button-row"><button className="button button-ghost" onClick={() => setTargetStatus(null)}>取消</button><button className={targetStatus === "SUSPENDED" ? "button button-danger" : "button button-primary"} disabled={busy || reason.trim().length < 3} onClick={() => void changeStatus()}>{busy ? "提交中…" : "确认提交"}</button></div></div>}
    <article className="panel"><h2>最近平台审计记录</h2>{logs.length === 0 ? <p className="muted">暂无记录</p> : <div className="audit-list">{logs.map(log => <div className="audit-item" key={log.id}><div><strong>{log.action}</strong><small>{log.previous_state || "—"} → {log.new_state || "—"}</small></div><time>{new Date(log.created_at).toLocaleString()}</time></div>)}</div>}</article>
  </div>;
}
