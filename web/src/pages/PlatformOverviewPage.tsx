import { useEffect, useState } from "react";
import { Activity, Building2, CreditCard, Users, Wifi } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest, type PlatformOverview } from "../lib/api";

export function PlatformOverviewPage() {
  const { session } = useAuth();
  const [data, setData] = useState<PlatformOverview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (session?.kind !== "platform") return;
    apiRequest<PlatformOverview>("/platform/admin/overview", session.token)
      .then(setData).catch(e => setError(e instanceof Error ? e.message : "无法读取平台总览"))
      .finally(() => setLoading(false));
  }, [session]);
  if (loading) return <div className="loading">正在加载平台数据…</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return null;
  const cards = [
    { label: "租户总数", value: data.tenants_total, icon: Building2, note: "全部注册租户" },
    { label: "平台用户", value: data.users_active, icon: Users, note: `共 ${data.users_total} 个账号` },
    { label: "活跃设备", value: data.devices_active, icon: Wifi, note: "当前 ACTIVE 设备" },
    { label: "待审核付款", value: data.payments_pending, icon: CreditCard, note: "平台订阅付款" },
  ];
  return <div className="page-stack">
    <div className="page-heading"><div><span className="eyebrow">CONTROL PLANE</span><h1>平台总览</h1><p>平台租户、身份、设备和订阅运营概况。</p></div><Link className="button button-secondary" to="/platform/tenants">管理租户</Link></div>
    <div className="stat-grid">{cards.map(card => { const Icon = card.icon; return <article className="stat-card" key={card.label}><div className="stat-icon"><Icon size={19}/></div><span>{card.label}</span><strong>{card.value.toLocaleString()}</strong><small>{card.note}</small></article>; })}</div>
    <div className="content-grid">
      <article className="panel"><div className="panel-heading"><div><h2>租户状态分布</h2><p>来自平台控制库的实时统计</p></div><Activity size={18}/></div>
        {Object.entries(data.tenants_by_status).length === 0 ? <p className="muted">暂无租户</p> : Object.entries(data.tenants_by_status).map(([status, count]) => <div className="status-row" key={status}><span><i className={`status-dot status-${status.toLowerCase()}`}/>{status}</span><strong>{count}</strong></div>)}
      </article>
      <article className="panel"><div className="panel-heading"><div><h2>平台运营指标</h2><p>需要持续关注的待处理项目</p></div></div>
        <div className="metric-line"><span>活跃成员关系</span><strong>{data.memberships_active}</strong></div>
        <div className="metric-line"><span>待处理平台付款</span><strong>{data.payments_pending}</strong></div>
        <div className="metric-line"><span>未结平台账单</span><strong>{data.invoices_open}</strong></div>
      </article>
    </div>
  </div>;
}
