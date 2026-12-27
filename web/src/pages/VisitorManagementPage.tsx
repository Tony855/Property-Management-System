import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Check, Clock, LogIn, LogOut, RefreshCw, UserRound, X } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization={id:string;name:string};
type Building={id:string;organization_id:string;name:string};
type Room={id:string;building_id:string;code:string};
type Person={id:string;name:string;organization_id?:string|null;is_active:boolean};
type VisitorPass={id:string;organization_id:string;room_id?:string|null;host_person_id?:string|null;visitor_name:string;visitor_phone?:string|null;purpose:string;expected_start_at:string;expected_end_at:string;status:string;created_by:string;approved_by?:string|null;approved_at?:string|null;checked_in_at?:string|null;checked_out_at?:string|null;created_at:string};
type VisitorEvent={id:string;visitor_pass_id:string;actor_user_id:string;event_type:string;note?:string|null;created_at:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
function localDateTime(value:Date){return new Date(value.getTime()-value.getTimezoneOffset()*60000).toISOString().slice(0,16);}
const statusLabels:Record<string,string>={PENDING:"待审批",APPROVED:"已批准",REJECTED:"已拒绝",CANCELLED:"已取消",CHECKED_IN:"已入场",CHECKED_OUT:"已离场"};
const eventLabels:Record<string,string>={CREATED:"预约提交",APPROVED:"审批通过",REJECTED:"审批拒绝",CANCELLED:"预约取消",CHECKED_IN:"登记入场",CHECKED_OUT:"登记离场"};

export function VisitorManagementPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const role=session?.kind==="tenant"?session.role:"";
  const canManage=["TENANT_OWNER","TENANT_ADMIN","PROPERTY_MANAGER"].includes(role);
  const canOperate=!!role&&role!=="VIEWER";
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [buildings,setBuildings]=useState<Building[]>([]);
  const [rooms,setRooms]=useState<Room[]>([]);
  const [people,setPeople]=useState<Person[]>([]);
  const [passes,setPasses]=useState<VisitorPass[]>([]);
  const [events,setEvents]=useState<VisitorEvent[]>([]);
  const [selectedId,setSelectedId]=useState("");
  const [organizationFilter,setOrganizationFilter]=useState("");
  const [statusFilter,setStatusFilter]=useState("all");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [organizationId,setOrganizationId]=useState("");
  const [roomId,setRoomId]=useState("");
  const [hostId,setHostId]=useState("");
  const [visitorName,setVisitorName]=useState("");
  const [visitorPhone,setVisitorPhone]=useState("");
  const [purpose,setPurpose]=useState("");
  const [startAt,setStartAt]=useState(()=>localDateTime(new Date()));
  const [endAt,setEndAt]=useState(()=>localDateTime(new Date(Date.now()+60*60*1000)));

  const buildingById=useMemo(()=>Object.fromEntries(buildings.map(x=>[x.id,x])),[buildings]);
  const peopleById=useMemo(()=>Object.fromEntries(people.map(x=>[x.id,x])),[people]);
  const orgRooms=rooms.filter(x=>buildingById[x.building_id]?.organization_id===organizationId);
  const orgPeople=people.filter(x=>x.is_active&&x.organization_id===organizationId);
  const filtered=passes.filter(x=>(!organizationFilter||x.organization_id===organizationFilter)&&(statusFilter==="all"||x.status===statusFilter));
  const selected=passes.find(x=>x.id===selectedId);

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,bldgs,units,persons,result]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Building[]>("/buildings",token),
      apiRequest<Room[]>("/rooms",token),
      apiRequest<Person[]>("/persons",token),
      apiRequest<{items:VisitorPass[];total:number}>("/visitors?limit=100",token),
    ]);
    setOrganizations(orgs);setBuildings(bldgs);setRooms(units);setPeople(persons);setPasses(result.items);
    setOrganizationId(current=>orgs.some(x=>x.id===current)?current:orgs[0]?.id||"");
    setSelectedId(current=>result.items.some(x=>x.id===current)?current:result.items[0]?.id||"");
  },[token]);

  const loadEvents=useCallback(async(id:string)=>{
    if(!id)return;
    const rows=await apiRequest<VisitorEvent[]>(`/visitors/${id}/events`,token);
    setEvents(rows);
  },[token]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);
  useEffect(()=>{if(selectedId)loadEvents(selectedId).catch(e=>setError(errorMessage(e)));else setEvents([]);},[selectedId,loadEvents]);

  async function refresh(message?:string){
    await loadData();
    if(selectedId)await loadEvents(selectedId);
    if(message)setNotice(message);
  }

  function createPass(event:FormEvent){
    event.preventDefault();
    if(!organizationId||visitorName.trim().length<2||purpose.trim().length<2||!startAt||!endAt){setError("请填写组织、访客姓名、来访事由和有效预约时间。");return;}
    if(new Date(endAt)<=new Date(startAt)){setError("离开时间必须晚于到访时间。");return;}
    setBusy("create");setError("");setNotice("");
    apiRequest<VisitorPass>("/visitors",token,{method:"POST",body:JSON.stringify({
      organization_id:organizationId,room_id:roomId||null,host_person_id:hostId||null,
      visitor_name:visitorName.trim(),visitor_phone:visitorPhone.trim()||null,purpose:purpose.trim(),
      expected_start_at:new Date(startAt).toISOString(),expected_end_at:new Date(endAt).toISOString(),
    })}).then(async result=>{
      setVisitorName("");setVisitorPhone("");setPurpose("");setRoomId("");setHostId("");setSelectedId(result.id);
      await loadData();await loadEvents(result.id);setNotice("访客预约已提交，等待管理员审批。");
    }).catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function action(pass:VisitorPass,operation:"approve"|"reject"|"cancel"|"check-in"|"check-out"){
    const labels:Record<string,string>={approve:"批准访客",reject:"拒绝访客",cancel:"取消预约","check-in":"登记入场","check-out":"登记离场"};
    const note=window.prompt(`${labels[operation]}备注（可留空）`)||"";
    setBusy(pass.id);setError("");setNotice("");
    try{
      await apiRequest(`/visitors/${pass.id}/${operation}`,token,{method:"POST",body:JSON.stringify({note})});
      await loadData();await loadEvents(pass.id);setNotice(`${labels[operation]}操作成功。`);
    }catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  return <div className="page-stack visitor-management-page">
    <div className="page-heading"><div><span className="eyebrow">VISITOR MANAGEMENT</span><h1>访客管理</h1><p>访客预约、管理员审批、有效时段控制、入场/离场登记和审计记录。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);refresh().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    {canOperate&&<section className="panel"><div className="panel-heading"><h2><UserRound size={18}/>登记访客预约</h2></div><form className="visitor-form" onSubmit={createPass}>
      <label>所属组织<select value={organizationId} onChange={e=>{setOrganizationId(e.target.value);setRoomId("");setHostId("");}} required><option value="">选择组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>接待房间（可选）<select value={roomId} onChange={e=>setRoomId(e.target.value)}><option value="">公共区域/未指定</option>{orgRooms.map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label>
      <label>接待人（可选）<select value={hostId} onChange={e=>setHostId(e.target.value)}><option value="">未指定接待人</option>{orgPeople.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>访客姓名<input value={visitorName} onChange={e=>setVisitorName(e.target.value)} minLength={2} maxLength={120} required/></label>
      <label>联系电话（可选）<input value={visitorPhone} onChange={e=>setVisitorPhone(e.target.value)} maxLength={40}/></label>
      <label>来访事由<input value={purpose} onChange={e=>setPurpose(e.target.value)} minLength={2} maxLength={500} required/></label>
      <label>预计到访时间<input type="datetime-local" value={startAt} onChange={e=>setStartAt(e.target.value)} required/></label>
      <label>预计离开时间<input type="datetime-local" value={endAt} onChange={e=>setEndAt(e.target.value)} required/></label>
      <button className="button button-primary" type="submit" disabled={!!busy||!organizationId}>{busy==="create"?"提交中…":"提交访客预约"}</button>
    </form></section>}
    <section className="panel"><div className="panel-heading"><h2><Clock size={18}/>访客预约清单</h2><span className="muted">{filtered.length} 条</span></div>
      <div className="visitor-filters"><label>组织<select value={organizationFilter} onChange={e=>setOrganizationFilter(e.target.value)}><option value="">全部组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>状态<select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="all">全部状态</option>{Object.entries(statusLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label></div>
      {loading?<div className="loading">正在加载访客预约…</div>:<div className="table-scroll"><table className="visitor-table"><thead><tr><th>访客</th><th>组织/房间</th><th>接待人</th><th>预约时段</th><th>状态</th><th>操作</th></tr></thead><tbody>{filtered.map(x=><tr key={x.id} className={selectedId===x.id?"selected-row":""} onClick={()=>setSelectedId(x.id)}><td><strong>{x.visitor_name}</strong><small>{x.visitor_phone||"未提供电话"} · {x.purpose}</small></td><td>{organizations.find(o=>o.id===x.organization_id)?.name||x.organization_id}<small>{x.room_id||"公共区域"}</small></td><td>{peopleById[x.host_person_id||""]?.name||"未指定"}</td><td>{new Date(x.expected_start_at).toLocaleString()}<small>至 {new Date(x.expected_end_at).toLocaleString()}</small></td><td>{statusLabels[x.status]||x.status}</td><td><div className="visitor-actions" onClick={e=>e.stopPropagation()}>{canManage&&x.status==="PENDING"&&<><button className="button button-primary button-small" disabled={!!busy} onClick={()=>void action(x,"approve")}><Check size={13}/>批准</button><button className="button button-danger button-small" disabled={!!busy} onClick={()=>void action(x,"reject")}><X size={13}/>拒绝</button></>}{canManage&&["PENDING","APPROVED"].includes(x.status)&&<button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void action(x,"cancel")}>取消</button>}{canOperate&&x.status==="APPROVED"&&<button className="button button-primary button-small" disabled={!!busy} onClick={()=>void action(x,"check-in")}><LogIn size={13}/>入场</button>}{canOperate&&x.status==="CHECKED_IN"&&<button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void action(x,"check-out")}><LogOut size={13}/>离场</button>}</div></td></tr>)}{filtered.length===0&&<tr><td colSpan={6} className="empty-cell">暂无访客预约。</td></tr>}</tbody></table></div>}
    </section>
    {selected&&<section className="panel"><div className="panel-heading"><h2>访客出入场审计记录</h2><span className="muted">{events.length} 条事件</span></div><ol className="visitor-timeline">{events.map(x=><li key={x.id}><div><strong>{eventLabels[x.event_type]||x.event_type}</strong><span>{x.note||"—"}</span></div><time>{new Date(x.created_at).toLocaleString()}</time></li>)}</ol></section>}
    {!canOperate&&<div className="notice">当前角色为只读权限，不能登记或处理访客预约。</div>}
  </div>;
}
