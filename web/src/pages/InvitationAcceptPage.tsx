import { useState, type FormEvent } from "react";
import { CheckCircle2, KeyRound, LogOut } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Accepted={user_id:string;username:string;tenant_id:string;tenant_slug:string;role:string;is_active:boolean;invitation_status:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"邀请接受失败，请检查令牌和账号身份。"}

export function InvitationAcceptPage(){
  const {session,logout}=useAuth();
  const navigate=useNavigate();
  const [params]=useSearchParams();
  const [invitationId,setInvitationId]=useState(params.get("id")||"");
  const [invitationToken,setInvitationToken]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [accepted,setAccepted]=useState<Accepted|null>(null);

  async function submit(event:FormEvent){
    event.preventDefault();
    if(session?.kind!=="platform"){setError("请先使用受邀的现有平台账号登录。");return;}
    if(!invitationId.trim()||invitationToken.trim().length<32){setError("请输入邀请 ID 和有效邀请令牌。");return;}
    setBusy(true);setError("");
    try{
      const result=await apiRequest<Accepted>(`/tenant/members/invitations/${encodeURIComponent(invitationId.trim())}/accept`,session.token,{
        method:"POST",body:JSON.stringify({token:invitationToken.trim()}),
      });
      setAccepted(result);setInvitationToken("");
    }catch(e){setError(errorMessage(e));}
    finally{setBusy(false);}
  }

  if(session?.kind!=="platform")return <div className="auth-page"><div className="auth-card"><h1>接受租户邀请</h1><p>请先登录受邀的现有平台账号，然后重新打开邀请链接。</p><button className="button button-primary" onClick={()=>navigate("/login")}>前往登录</button></div></div>;

  return <div className="auth-page invitation-accept-page"><div className="auth-card">
    <span className="eyebrow">VERIFIED TENANT INVITATION</span>
    <h1>接受租户邀请</h1>
    <p>当前平台身份：{session.kind==="platform"?"已登录":""}。只有与邀请目标完全匹配的账号可以接受。</p>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {accepted?<div className="invitation-accepted"><CheckCircle2 size={28}/><h2>加入成功</h2><p>账号：{accepted.username}</p><p>租户：{accepted.tenant_slug}</p><p>角色：{accepted.role}</p><p>请退出当前平台身份，然后在登录页选择租户登录，使用上方租户标识进入工作区。</p><button className="button button-primary" onClick={()=>{logout();navigate("/login");}}><LogOut size={15}/>退出并前往登录</button></div>:<form className="auth-form" onSubmit={submit}>
      <label>邀请 ID<input value={invitationId} onChange={e=>setInvitationId(e.target.value)} required/></label>
      <label>邀请令牌<input value={invitationToken} onChange={e=>setInvitationToken(e.target.value)} minLength={32} maxLength={128} autoComplete="off" required/></label>
      <button className="button button-primary" type="submit" disabled={busy||!invitationId.trim()||invitationToken.trim().length<32}>{busy?"验证并加入中…":<><KeyRound size={15}/>验证并加入租户</>}</button>
    </form>}
    <p className="auth-footer">邀请令牌只在创建时返回一次。不要将令牌放入 URL、截图或公开聊天记录。</p>
  </div></div>;
}
