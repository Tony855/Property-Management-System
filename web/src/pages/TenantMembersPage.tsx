import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Copy, MailPlus, RefreshCw, ShieldCheck, UserPlus, UserRound, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Member={user_id:string;username:string;role:string;is_active:boolean;created_at:string};
type Invitation={id:string;username:string;role:string;status:string;expires_at:string;created_at:string;accepted_at?:string|null;revoked_at?:string|null};
type InvitationCreated=Invitation&{invitation_token:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
const roleLabels:Record<string,string>={PROPERTY_MANAGER:"物业经理",STAFF:"员工",VIEWER:"只读"};
const statusLabels:Record<string,string>={PENDING:"待接受",ACCEPTED:"已接受",REVOKED:"已撤销",EXPIRED:"已过期"};

export function TenantMembersPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const canManage=session?.kind==="tenant"&&["TENANT_OWNER","TENANT_ADMIN"].includes(session.role);
  const [members,setMembers]=useState<Member[]>([]);
  const [invitations,setInvitations]=useState<Invitation[]>([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [username,setUsername]=useState("");
  const [password,setPassword]=useState("");
  const [role,setRole]=useState("STAFF");
  const [inviteUsername,setInviteUsername]=useState("");
  const [inviteRole,setInviteRole]=useState("STAFF");
  const [expiresHours,setExpiresHours]=useState("72");
  const [issuedInvitation,setIssuedInvitation]=useState<InvitationCreated|null>(null);

  const load=useCallback(async()=>{
    if(!token||!canManage){setMembers([]);setInvitations([]);return;}
    const [m,i]=await Promise.all([
      apiRequest<Member[]>("/tenant/members",token),
      apiRequest<Invitation[]>("/tenant/members/invitations",token),
    ]);
    setMembers(m);setInvitations(i);
  },[token,canManage]);

  useEffect(()=>{let active=true;load().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[load]);

  function createMember(event:FormEvent){
    event.preventDefault();
    if(password.length<12||password.length>72){setError("密码长度必须为 12 至 72 个字符。");return;}
    setBusy("member");setError("");setNotice("");
    apiRequest("/tenant/members",token,{method:"POST",body:JSON.stringify({username:username.trim(),password,role})})
      .then(async()=>{setUsername("");setPassword("");await load();setNotice("新成员账号已创建。请通过安全渠道交付初始密码，并要求用户登录后更改。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  function createInvitation(event:FormEvent){
    event.preventDefault();
    const hours=Number(expiresHours);
    if(!Number.isInteger(hours)||hours<1||hours>168){setError("邀请有效期必须为 1 至 168 小时。");return;}
    setBusy("invite");setError("");setNotice("");setIssuedInvitation(null);
    apiRequest<InvitationCreated>("/tenant/members/invitations",token,{method:"POST",body:JSON.stringify({
      username:inviteUsername.trim(),role:inviteRole,expires_in_hours:hours,
    })}).then(async result=>{setIssuedInvitation(result);setInviteUsername("");await load();setNotice("邀请已创建。原始邀请令牌仅在本次响应中返回，请立即复制并通过安全渠道交给指定账号。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function revoke(invitation:Invitation){
    if(!window.confirm(`确认撤销发给 ${invitation.username} 的邀请？`))return;
    setBusy(invitation.id);setError("");setNotice("");
    try{await apiRequest(`/tenant/members/invitations/${invitation.id}/revoke`,token,{method:"POST"});await load();setNotice("邀请已撤销。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function copyToken(){
    if(!issuedInvitation)return;
    try{await navigator.clipboard.writeText(issuedInvitation.invitation_token);setNotice("邀请令牌已复制。请勿公开发送或写入普通日志。");}
    catch{setError("浏览器不允许自动复制，请手动选择并复制邀请令牌。");}
  }

  if(!canManage)return <div className="page-stack"><div className="page-heading"><div><span className="eyebrow">TENANT MEMBERS</span><h1>成员与邀请</h1></div></div><div className="alert alert-error">当前账号没有成员管理权限。</div></div>;

  return <div className="page-stack tenant-members-page">
    <div className="page-heading"><div><span className="eyebrow">TENANT MEMBERS</span><h1>成员与邀请管理</h1><p>管理租户成员角色，并通过已验证邀请加入已有平台账号。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);load().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    {issuedInvitation&&<section className="panel invitation-token-panel"><div><MailPlus size={18}/><strong>邀请令牌（仅本次显示）</strong></div><p>目标账号：{issuedInvitation.username} · 角色：{roleLabels[issuedInvitation.role]||issuedInvitation.role} · 到期：{new Date(issuedInvitation.expires_at).toLocaleString()}</p><code>{issuedInvitation.invitation_token}</code><div className="button-row"><button className="button button-primary button-small" onClick={()=>void copyToken()}><Copy size={14}/>复制令牌</button><Link className="button button-ghost button-small" to={`/invitation/accept?id=${encodeURIComponent(issuedInvitation.id)}`}>打开接受邀请入口</Link></div><small>令牌只保存 SHA-256 摘要；本页面关闭后无法再次取回原始令牌。</small></section>}
    <div className="member-forms-grid">
      <section className="panel"><div className="panel-heading"><h2><UserPlus size={18}/>创建新成员账号</h2></div><form className="member-form" onSubmit={createMember}>
        <label>新用户名<input value={username} onChange={e=>setUsername(e.target.value)} minLength={3} maxLength={254} required/></label>
        <label>初始密码<input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={12} maxLength={72} autoComplete="new-password" required/></label>
        <label>成员角色<select value={role} onChange={e=>setRole(e.target.value)}><option value="PROPERTY_MANAGER">物业经理</option><option value="STAFF">员工</option><option value="VIEWER">只读</option></select></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!username.trim()||password.length<12}>{busy==="member"?"创建中…":"创建成员"}</button>
        <small>只创建全新全局账号。若用户名已存在，必须使用右侧邀请流程，不允许仅凭用户名接管已有账号。</small>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><MailPlus size={18}/>邀请已有平台账号</h2></div><form className="member-form" onSubmit={createInvitation}>
        <label>现有平台用户名<input value={inviteUsername} onChange={e=>setInviteUsername(e.target.value)} minLength={3} maxLength={254} required/></label>
        <label>加入后角色<select value={inviteRole} onChange={e=>setInviteRole(e.target.value)}><option value="PROPERTY_MANAGER">物业经理</option><option value="STAFF">员工</option><option value="VIEWER">只读</option></select></label>
        <label>有效期<select value={expiresHours} onChange={e=>setExpiresHours(e.target.value)}><option value="24">24 小时</option><option value="72">72 小时</option><option value="168">7 天</option></select></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!inviteUsername.trim()}>{busy==="invite"?"创建中…":"创建安全邀请"}</button>
        <small>目标必须是已存在且启用的平台账号；接受时必须用该账号的平台身份 token，并与邀请用户名精确匹配。</small>
      </form></section>
    </div>
    <section className="panel"><div className="panel-heading"><h2><UserRound size={18}/>当前成员</h2><span className="muted">{members.length} 人</span></div>{loading?<div className="loading">正在加载成员…</div>:<div className="table-scroll"><table className="member-table"><thead><tr><th>用户名</th><th>角色</th><th>状态</th><th>加入时间</th></tr></thead><tbody>{members.map(x=><tr key={x.user_id}><td>{x.username}</td><td>{roleLabels[x.role]||x.role}</td><td>{x.is_active?"启用":"停用"}</td><td>{new Date(x.created_at).toLocaleString()}</td></tr>)}{members.length===0&&<tr><td colSpan={4} className="empty-cell">暂无成员。</td></tr>}</tbody></table></div>}</section>
    <section className="panel"><div className="panel-heading"><h2><MailPlus size={18}/>邀请记录</h2><span className="muted">{invitations.length} 条</span></div><div className="table-scroll"><table className="member-table"><thead><tr><th>目标账号</th><th>角色</th><th>状态</th><th>到期时间</th><th>创建时间</th><th>操作</th></tr></thead><tbody>{invitations.map(x=><tr key={x.id}><td>{x.username}</td><td>{roleLabels[x.role]||x.role}</td><td>{statusLabels[x.status]||x.status}</td><td>{new Date(x.expires_at).toLocaleString()}</td><td>{new Date(x.created_at).toLocaleString()}</td><td>{x.status==="PENDING"?<button className="button button-danger button-small" disabled={!!busy} onClick={()=>void revoke(x)}><XCircle size={13}/>撤销</button>:"—"}</td></tr>)}{invitations.length===0&&<tr><td colSpan={6} className="empty-cell">暂无邀请记录。</td></tr>}</tbody></table></div></section>
    <div className="notice"><ShieldCheck size={17}/>成员数量配额、账号唯一性、邀请有效期、一次性接受和审计日志均由平台控制库事务强制执行。</div>
  </div>;
}
