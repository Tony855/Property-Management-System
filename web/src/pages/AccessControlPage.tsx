import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { DoorOpen, KeyRound, RefreshCw, ShieldCheck, ShieldX, UserRound } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization={id:string;name:string};
type Building={id:string;organization_id:string;name:string};
type Room={id:string;building_id:string;code:string};
type Person={id:string;name:string;person_type:string;organization_id?:string|null;is_active:boolean};
type Credential={id:string;person_id:string;room_id:string;credential_code:string;valid_from?:string|null;valid_to?:string|null;status:string;created_at:string};
type AccessLog={id:string;credential_id?:string|null;room_id:string;person_id?:string|null;action:string;note?:string|null;occurred_at:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
function makeCredentialCode(){const bytes=new Uint8Array(24);window.crypto.getRandomValues(bytes);return Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("").toUpperCase();}
function masked(value:string){return value.length<12?"••••••••":value.slice(0,4)+"••••••••"+value.slice(-4);}
const statusLabels:Record<string,string>={active:"有效",revoked:"已撤销",expired:"已过期"};
const actionLabels:Record<string,string>={granted:"允许",denied:"拒绝"};
const personLabels:Record<string,string>={tenant:"住户",dorm_resident:"宿舍人员",employee:"企业员工",staff:"物业员工"};

export function AccessControlPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const canManage=session?.kind==="tenant"&&["TENANT_OWNER","TENANT_ADMIN"].includes(session.role);
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [buildings,setBuildings]=useState<Building[]>([]);
  const [rooms,setRooms]=useState<Room[]>([]);
  const [people,setPeople]=useState<Person[]>([]);
  const [credentials,setCredentials]=useState<Credential[]>([]);
  const [logs,setLogs]=useState<AccessLog[]>([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [personId,setPersonId]=useState("");
  const [roomId,setRoomId]=useState("");
  const [credentialCode,setCredentialCode]=useState(()=>makeCredentialCode());
  const [validFrom,setValidFrom]=useState("");
  const [validTo,setValidTo]=useState("");
  const [roomFilter,setRoomFilter]=useState("");
  const [personFilter,setPersonFilter]=useState("");
  const [revealed,setRevealed]=useState<Record<string,boolean>>({});
  const [issuedCode,setIssuedCode]=useState("");

  const roomById=useMemo(()=>Object.fromEntries(rooms.map(x=>[x.id,x])),[rooms]);
  const personById=useMemo(()=>Object.fromEntries(people.map(x=>[x.id,x])),[people]);
  const buildingById=useMemo(()=>Object.fromEntries(buildings.map(x=>[x.id,x])),[buildings]);

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,bldgs,units,persons,creds,accessLogs]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Building[]>("/buildings",token),
      apiRequest<Room[]>("/rooms",token),
      apiRequest<Person[]>("/persons",token),
      apiRequest<Credential[]>("/access/credentials",token),
      apiRequest<AccessLog[]>("/access/logs",token),
    ]);
    setOrganizations(orgs);setBuildings(bldgs);setRooms(units);setPeople(persons);setCredentials(creds);setLogs(accessLogs);
  },[token]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);

  const filteredCredentials=credentials.filter(x=>(!roomFilter||x.room_id===roomFilter)&&(!personFilter||x.person_id===personFilter));
  const filteredLogs=logs.filter(x=>(!roomFilter||x.room_id===roomFilter)&&(!personFilter||x.person_id===personFilter));

  function issue(event:FormEvent){
    event.preventDefault();
    if(!personId||!roomId||credentialCode.trim().length<16){setError("请选择人员、房间并生成至少 16 位随机凭证编码。");return;}
    if(validFrom&&validTo&&validTo<validFrom){setError("凭证结束日期不能早于开始日期。");return;}
    setBusy("issue");setError("");setNotice("");setIssuedCode("");
    apiRequest<Credential>("/access/credentials",token,{method:"POST",body:JSON.stringify({
      person_id:personId,room_id:roomId,credential_code:credentialCode.trim(),
      valid_from:validFrom||null,valid_to:validTo||null,
    })}).then(async result=>{
      setIssuedCode(result.credential_code);setCredentialCode(makeCredentialCode());setValidFrom("");setValidTo("");
      await loadData();setNotice("门禁凭证已签发。请按安全流程将编码配置到授权介质中。");
    }).catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function revoke(credential:Credential){
    if(!window.confirm("确认撤销该门禁凭证？撤销后不能再次用于通行。"))return;
    setBusy(credential.id);setError("");setNotice("");
    try{await apiRequest(`/access/credentials/${credential.id}/revoke`,token,{method:"POST"});await loadData();setNotice("门禁凭证已撤销。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function copyIssued(){
    try{await navigator.clipboard.writeText(issuedCode);setNotice("凭证编码已复制，请安全保存并交付授权介质。");}
    catch{setError("浏览器不允许自动复制，请手动选择并复制凭证编码。");}
  }

  function regenerate(){try{setCredentialCode(makeCredentialCode());setError("");}catch{setError("浏览器安全随机数生成器不可用，无法签发凭证。");}}

  return <div className="page-stack access-control-page">
    <div className="page-heading"><div><span className="eyebrow">ACCESS CONTROL</span><h1>门禁凭证与通行记录</h1><p>签发、撤销门禁凭证，并查看授权范围内的通行结果。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);loadData().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    {issuedCode&&<section className="panel issued-access-code"><div><KeyRound size={18}/><strong>新签发凭证编码</strong></div><code>{issuedCode}</code><p>凭证编码已写入数据库。请通过安全渠道配置到授权卡片/设备，避免在普通聊天或日志中传播。</p><button className="button button-primary button-small" onClick={()=>void copyIssued()}>复制凭证编码</button></section>}
    {canManage&&<section className="panel"><div className="panel-heading"><h2><ShieldCheck size={18}/>签发门禁凭证</h2></div><form className="access-form" onSubmit={issue}>
      <label>人员<select value={personId} onChange={e=>setPersonId(e.target.value)} required><option value="">选择人员</option>{people.filter(x=>x.is_active).map(x=><option key={x.id} value={x.id}>{x.name} · {personLabels[x.person_type]||x.person_type}</option>)}</select></label>
      <label>房间/单元<select value={roomId} onChange={e=>setRoomId(e.target.value)} required><option value="">选择房间</option>{rooms.map(x=><option key={x.id} value={x.id}>{organizations.find(o=>o.id===buildingById[x.building_id]?.organization_id)?.name||"组织"} · {x.code}</option>)}</select></label>
      <label>凭证编码<div className="access-code-input"><input value={credentialCode} onChange={e=>setCredentialCode(e.target.value)} minLength={16} maxLength={100} required/><button type="button" className="button button-ghost button-small" onClick={regenerate}>重新生成</button></div></label>
      <div className="access-inline-fields"><label>生效日期<input type="date" value={validFrom} onChange={e=>setValidFrom(e.target.value)}/></label><label>失效日期<input type="date" value={validTo} onChange={e=>setValidTo(e.target.value)}/></label></div>
      <button className="button button-primary" type="submit" disabled={!!busy||!personId||!roomId||credentialCode.trim().length<16}>{busy==="issue"?"签发中…":"签发凭证"}</button>
      <small>系统默认生成 192-bit 随机编码。员工跨组织宿舍门禁须先存在有效企业-宿舍关联和 ACTIVE EmployeeProfile；后端会再次校验。</small>
    </form></section>}
    <section className="panel"><div className="panel-heading"><h2><KeyRound size={18}/>门禁凭证清单</h2><span className="muted">{filteredCredentials.length} 条</span></div>
      <div className="access-filters"><label>房间<select value={roomFilter} onChange={e=>setRoomFilter(e.target.value)}><option value="">全部房间</option>{rooms.map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label><label>人员<select value={personFilter} onChange={e=>setPersonFilter(e.target.value)}><option value="">全部人员</option>{people.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></div>
      {loading?<div className="loading">正在加载门禁数据…</div>:<div className="table-scroll"><table className="access-table"><thead><tr><th>人员</th><th>房间</th><th>凭证编码</th><th>有效期</th><th>状态</th><th>签发时间</th><th>操作</th></tr></thead><tbody>{filteredCredentials.map(x=><tr key={x.id}><td>{personById[x.person_id]?.name||x.person_id}</td><td>{roomById[x.room_id]?.code||x.room_id}</td><td><code>{revealed[x.id]?x.credential_code:masked(x.credential_code)}</code> <button className="text-button" onClick={()=>setRevealed(v=>({...v,[x.id]:!v[x.id]}))}>{revealed[x.id]?"隐藏":"显示"}</button></td><td>{x.valid_from||"立即"} – {x.valid_to||"长期"}</td><td>{statusLabels[x.status.toLowerCase()]||x.status}</td><td>{new Date(x.created_at).toLocaleString()}</td><td>{canManage&&x.status.toLowerCase()==="active"?<button className="button button-danger button-small" disabled={!!busy} onClick={()=>void revoke(x)}><ShieldX size={13}/>撤销</button>:"—"}</td></tr>)}{filteredCredentials.length===0&&<tr><td colSpan={7} className="empty-cell">暂无门禁凭证。</td></tr>}</tbody></table></div>}
    </section>
    <section className="panel"><div className="panel-heading"><h2><DoorOpen size={18}/>通行记录</h2><span className="muted">最多显示最近 500 条</span></div><div className="table-scroll"><table className="access-table"><thead><tr><th>时间</th><th>人员</th><th>房间</th><th>结果</th><th>原因</th></tr></thead><tbody>{filteredLogs.map(x=><tr key={x.id}><td>{new Date(x.occurred_at).toLocaleString()}</td><td>{personById[x.person_id||""]?.name||"未知/未识别"}</td><td>{roomById[x.room_id]?.code||x.room_id}</td><td><span className={`access-result ${x.action.toLowerCase()}`}>{actionLabels[x.action.toLowerCase()]||x.action}</span></td><td>{x.note||"—"}</td></tr>)}{filteredLogs.length===0&&<tr><td colSpan={5} className="empty-cell">暂无通行记录。</td></tr>}</tbody></table></div></section>
    {!canManage&&<div className="notice"><UserRound size={17}/>当前账号可查看授权组织范围内的凭证和通行记录；签发/撤销需要租户管理员权限。</div>}
  </div>;
}
