import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { ClipboardList, MessageSquare, Plus, RefreshCw, Wrench } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization={id:string;name:string};
type Building={id:string;organization_id:string;name:string};
type Room={id:string;building_id:string;code:string};
type Person={id:string;name:string;organization_id?:string|null;is_active:boolean;person_type:string};
type Member={user_id:string;username:string;role:string;is_active:boolean};
type WorkOrder={id:string;organization_id:string;room_id?:string|null;reporter_person_id?:string|null;title:string;description:string;category:string;priority:string;status:string;assigned_user_id?:string|null;created_by:string;created_at:string;updated_at:string;completed_at?:string|null};
type WorkOrderEvent={id:string;work_order_id:string;actor_user_id:string;event_type:string;previous_status?:string|null;new_status?:string|null;note?:string|null;created_at:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
const statusLabels:Record<string,string>={SUBMITTED:"待受理",ACCEPTED:"已受理",IN_PROGRESS:"处理中",WAITING_PARTS:"等待配件",COMPLETED:"已完成",REJECTED:"已拒绝",CANCELLED:"已取消"};
const priorityLabels:Record<string,string>={LOW:"低",NORMAL:"普通",HIGH:"高",URGENT:"紧急"};
const eventLabels:Record<string,string>={CREATED:"创建",ASSIGNED:"分派",STATUS_CHANGED:"状态变更",COMMENT:"备注"};
const transitions:Record<string,string[]>={SUBMITTED:["ACCEPTED","REJECTED","CANCELLED"],ACCEPTED:["IN_PROGRESS","CANCELLED"],IN_PROGRESS:["WAITING_PARTS","COMPLETED","CANCELLED"],WAITING_PARTS:["IN_PROGRESS","CANCELLED"]};

export function MaintenanceWorkOrdersPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const canManage=session?.kind==="tenant"&&["TENANT_OWNER","TENANT_ADMIN"].includes(session.role);
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [buildings,setBuildings]=useState<Building[]>([]);
  const [rooms,setRooms]=useState<Room[]>([]);
  const [people,setPeople]=useState<Person[]>([]);
  const [members,setMembers]=useState<Member[]>([]);
  const [orders,setOrders]=useState<WorkOrder[]>([]);
  const [events,setEvents]=useState<WorkOrderEvent[]>([]);
  const [selectedOrderId,setSelectedOrderId]=useState("");
  const [organizationFilter,setOrganizationFilter]=useState("");
  const [statusFilter,setStatusFilter]=useState("all");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [organizationId,setOrganizationId]=useState("");
  const [roomId,setRoomId]=useState("");
  const [reporterId,setReporterId]=useState("");
  const [title,setTitle]=useState("");
  const [description,setDescription]=useState("");
  const [category,setCategory]=useState("GENERAL");
  const [priority,setPriority]=useState("NORMAL");
  const [assigneeId,setAssigneeId]=useState("");
  const [actionNote,setActionNote]=useState("");
  const [comment,setComment]=useState("");

  const buildingById=useMemo(()=>Object.fromEntries(buildings.map(x=>[x.id,x])),[buildings]);
  const roomById=useMemo(()=>Object.fromEntries(rooms.map(x=>[x.id,x])),[rooms]);
  const personById=useMemo(()=>Object.fromEntries(people.map(x=>[x.id,x])),[people]);
  const memberById=useMemo(()=>Object.fromEntries(members.map(x=>[x.user_id,x])),[members]);
  const orgRooms=useMemo(()=>rooms.filter(x=>buildingById[x.building_id]?.organization_id===organizationId),[rooms,buildingById,organizationId]);
  const orgPeople=useMemo(()=>people.filter(x=>x.organization_id===organizationId&&x.is_active),[people,organizationId]);
  const filteredOrders=orders.filter(x=>(!organizationFilter||x.organization_id===organizationFilter)&&(statusFilter==="all"||x.status===statusFilter));
  const selectedOrder=orders.find(x=>x.id===selectedOrderId);

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,bldgs,units,persons,result]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Building[]>("/buildings",token),
      apiRequest<Room[]>("/rooms",token),
      apiRequest<Person[]>("/persons",token),
      apiRequest<{items:WorkOrder[];total:number}>("/maintenance/work-orders?limit=100",token),
    ]);
    setOrganizations(orgs);setBuildings(bldgs);setRooms(units);setPeople(persons);setOrders(result.items);
    setOrganizationId(current=>orgs.some(x=>x.id===current)?current:orgs[0]?.id||"");
    setSelectedOrderId(current=>result.items.some(x=>x.id===current)?current:result.items[0]?.id||"");
    if(canManage){const users=await apiRequest<Member[]>("/tenant/members",token);setMembers(users);}
    else setMembers([]);
  },[token,canManage]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);

  const loadEvents=useCallback(async(id:string)=>{
    if(!id)return;
    const rows=await apiRequest<WorkOrderEvent[]>(`/maintenance/work-orders/${id}/events`,token);
    setEvents(rows);
  },[token]);
  useEffect(()=>{if(selectedOrderId)loadEvents(selectedOrderId).catch(e=>setError(errorMessage(e)));else setEvents([]);},[selectedOrderId,loadEvents]);

  async function refresh(success?:string){
    await loadData();
    if(selectedOrderId)await loadEvents(selectedOrderId);
    if(success)setNotice(success);
  }

  function createOrder(event:FormEvent){
    event.preventDefault();
    if(!organizationId||title.trim().length<3||description.trim().length<3){setError("请选择组织并填写有效标题和报修描述。");return;}
    setBusy("create");setError("");setNotice("");
    apiRequest<WorkOrder>("/maintenance/work-orders",token,{method:"POST",body:JSON.stringify({
      organization_id:organizationId,room_id:roomId||null,reporter_person_id:reporterId||null,
      title:title.trim(),description:description.trim(),category,priority,
    })}).then(async result=>{setTitle("");setDescription("");setRoomId("");setReporterId("");setSelectedOrderId(result.id);await loadData();await loadEvents(result.id);setNotice("维修工单已提交。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function assignOrder(event:FormEvent){
    event.preventDefault();if(!selectedOrder)return;
    setBusy("assign");setError("");setNotice("");
    try{await apiRequest(`/maintenance/work-orders/${selectedOrder.id}/assign`,token,{method:"POST",body:JSON.stringify({assigned_user_id:assigneeId||null,note:actionNote.trim()||"工单分派更新"})});setActionNote("");await refresh("工单分派已更新。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function changeStatus(status:string){
    if(!selectedOrder)return;
    if(actionNote.trim().length<3){setError("状态变更原因至少需要 3 个字符。");return;}
    setBusy("status");setError("");setNotice("");
    try{await apiRequest(`/maintenance/work-orders/${selectedOrder.id}/status`,token,{method:"POST",body:JSON.stringify({status,note:actionNote.trim()})});setActionNote("");await refresh("工单状态已更新。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function addComment(event:FormEvent){
    event.preventDefault();if(!selectedOrder||comment.trim().length<1)return;
    setBusy("comment");setError("");setNotice("");
    try{await apiRequest(`/maintenance/work-orders/${selectedOrder.id}/comments`,token,{method:"POST",body:JSON.stringify({note:comment.trim()})});setComment("");await loadEvents(selectedOrder.id);setNotice("工单备注已添加。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  return <div className="page-stack maintenance-work-orders-page">
    <div className="page-heading"><div><span className="eyebrow">MAINTENANCE</span><h1>维修工单</h1><p>报修提交、工单受理、人员分派、维修进度和完工验收记录。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);refresh().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    {canManage&&<section className="panel"><div className="panel-heading"><h2><Plus size={18}/>提交维修工单</h2></div><form className="work-order-form" onSubmit={createOrder}>
      <label>所属组织<select value={organizationId} onChange={e=>{setOrganizationId(e.target.value);setRoomId("");setReporterId("");}} required><option value="">选择组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>房间/单元（可选）<select value={roomId} onChange={e=>setRoomId(e.target.value)}><option value="">公共区域/未指定</option>{orgRooms.map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label>
      <label>报修人（可选）<select value={reporterId} onChange={e=>setReporterId(e.target.value)}><option value="">未指定</option>{orgPeople.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>工单类别<select value={category} onChange={e=>setCategory(e.target.value)}><option value="GENERAL">一般维修</option><option value="PLUMBING">给排水</option><option value="ELECTRICAL">电气</option><option value="HVAC">空调/暖通</option><option value="ACCESS">门禁</option><option value="CLEANING">清洁</option><option value="OTHER">其他</option></select></label>
      <label>优先级<select value={priority} onChange={e=>setPriority(e.target.value)}><option value="LOW">低</option><option value="NORMAL">普通</option><option value="HIGH">高</option><option value="URGENT">紧急</option></select></label>
      <label className="work-order-title">标题<input value={title} onChange={e=>setTitle(e.target.value)} minLength={3} maxLength={200} required/></label>
      <label className="work-order-description">报修描述<textarea value={description} onChange={e=>setDescription(e.target.value)} minLength={3} maxLength={5000} rows={3} required/></label>
      <button className="button button-primary" type="submit" disabled={!!busy||!organizationId||title.trim().length<3||description.trim().length<3}>{busy==="create"?"提交中…":"提交报修工单"}</button>
    </form></section>}
    <section className="panel"><div className="panel-heading"><h2><ClipboardList size={18}/>工单列表</h2><span className="muted">{filteredOrders.length} 条（最多加载 100 条）</span></div>
      <div className="work-order-filters"><label>组织<select value={organizationFilter} onChange={e=>setOrganizationFilter(e.target.value)}><option value="">全部组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>状态<select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="all">全部状态</option>{Object.entries(statusLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
      {loading?<div className="loading">正在加载维修工单…</div>:<div className="work-order-list">{filteredOrders.map(order=><button key={order.id} className={`work-order-item ${selectedOrderId===order.id?"selected":""}`} onClick={()=>setSelectedOrderId(order.id)}><span><strong>{order.title}</strong><small>{roomById[order.room_id||""]?.code||"公共区域"} · {order.category} · {new Date(order.created_at).toLocaleString()}</small></span><span className="work-order-item-meta"><b className={`priority-${order.priority.toLowerCase()}`}>{priorityLabels[order.priority]||order.priority}</b><small>{statusLabels[order.status]||order.status}</small></span></button>)}{filteredOrders.length===0&&<div className="empty-state">暂无维修工单。</div>}</div>}
    </section>
    {selectedOrder&&<section className="panel work-order-detail"><div className="panel-heading"><h2><Wrench size={18}/>{selectedOrder.title}</h2><span className="muted">{statusLabels[selectedOrder.status]||selectedOrder.status}</span></div>
      <p>{selectedOrder.description}</p><div className="work-order-meta"><span>类别：{selectedOrder.category}</span><span>优先级：{priorityLabels[selectedOrder.priority]||selectedOrder.priority}</span><span>房间：{roomById[selectedOrder.room_id||""]?.code||"公共区域"}</span><span>报修人：{personById[selectedOrder.reporter_person_id||""]?.name||"未指定"}</span><span>分派给：{memberById[selectedOrder.assigned_user_id||""]?.username||selectedOrder.assigned_user_id||"未分派"}</span></div>
      {canManage&&<form className="work-order-inline-form" onSubmit={assignOrder}><label>分派成员<select value={assigneeId} onChange={e=>setAssigneeId(e.target.value)}><option value="">取消分派</option>{members.filter(x=>x.is_active&&x.role!=="VIEWER").map(x=><option key={x.user_id} value={x.user_id}>{x.username} · {x.role}</option>)}</select></label><label>分派说明<input value={actionNote} onChange={e=>setActionNote(e.target.value)} maxLength={1000}/></label><button className="button button-ghost button-small" type="submit" disabled={!!busy||["COMPLETED","REJECTED","CANCELLED"].includes(selectedOrder.status)}>更新分派</button></form>}
      {transitions[selectedOrder.status]?.length>0&&<div className="work-order-status-actions"><label>状态变更原因<input value={actionNote} onChange={e=>setActionNote(e.target.value)} minLength={3} maxLength={1000} placeholder="填写处理说明"/></label>{transitions[selectedOrder.status].map(status=><button key={status} className="button button-ghost button-small" disabled={!!busy||actionNote.trim().length<3} onClick={()=>void changeStatus(status)}>{statusLabels[status]}</button>)}</div>}
      <form className="work-order-comment-form" onSubmit={addComment}><label><MessageSquare size={15}/>添加工单备注<textarea value={comment} onChange={e=>setComment(e.target.value)} rows={2} maxLength={2000} required/></label><button className="button button-ghost button-small" type="submit" disabled={!!busy||!comment.trim()}>添加备注</button></form>
      <div className="work-order-events"><strong>工单审计时间线</strong>{events.map(event=><div key={event.id}><span>{eventLabels[event.event_type]||event.event_type}</span><time>{new Date(event.created_at).toLocaleString()}</time><p>{event.note||"—"}{event.previous_status&&event.new_status?" · "+(statusLabels[event.previous_status]||event.previous_status)+" → "+(statusLabels[event.new_status]||event.new_status):""}</p></div>)}{events.length===0&&<small>暂无事件。</small>}</div>
    </section>}
    <div className="notice">工单事件记录由 PostgreSQL 触发器保护，不允许更新或删除。当前不自动修改房间占用状态、不自动生成维修费用账单；费用审批与资产维修记录将在后续批次接入。</div>
  </div>;
}
