import { useState, type FormEvent } from "react";
import { Building2, ShieldCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export function LoginPage() {
  const [kind, setKind] = useState<"platform" | "tenant">("platform");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { loginPlatform, loginTenant } = useAuth();
  const navigate = useNavigate();

  async function submit(event: FormEvent) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      if (kind === "platform") { await loginPlatform(username, password); navigate("/platform", { replace: true }); }
      else { await loginTenant(username, password, tenantSlug); navigate("/tenant", { replace: true }); }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "登录失败，请检查网络或服务状态");
    } finally { setBusy(false); }
  }

  return <main className="login-page"><section className="login-card">
    <div className="brand login-brand"><span className="brand-mark">E</span><span>EPMS<small>企业级综合物业管理系统</small></span></div>
    <h1>安全登录</h1><p className="muted">平台控制平面与客户租户业务使用独立身份票据。</p>
    <div className="login-tabs">
      <button className={kind === "platform" ? "active" : ""} onClick={() => setKind("platform")} type="button"><ShieldCheck size={16}/>平台管理员</button>
      <button className={kind === "tenant" ? "active" : ""} onClick={() => setKind("tenant")} type="button"><Building2 size={16}/>租户用户</button>
    </div>
    <form onSubmit={submit}>
      <label>用户名<input autoComplete="username" required value={username} onChange={e => setUsername(e.target.value)}/></label>
      <label>密码<input type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)}/></label>
      {kind === "tenant" && <label>租户标识（Slug）<input required value={tenantSlug} onChange={e => setTenantSlug(e.target.value)} placeholder="例如 acme-cambodia"/></label>}
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      <button className="button button-primary button-full" disabled={busy}>{busy ? "正在验证…" : "登录"}</button>
    </form>
    <p className="security-note">登录票据仅保存在当前页面内存中。刷新页面后需重新登录；平台票据不会被用作租户业务票据。</p>
  </section></main>;
}
