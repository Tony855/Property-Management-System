import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { CarFront, LogIn, LogOut, RefreshCw, Ticket, Warehouse } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization={id:string;name:string};
type Person={id:string;name:string;organization_id?:string|null;is_active:boolean};
type ParkingSpace={id:string;organization_id:string;space_code:string;location?:string|null;hourly_rate_usd:number;status:string};
type Vehicle={id:string;organization_id:string;person_id?:string|null;plate_number:string;vehicle_type:string;make_model?:string|null;color?:string|null;is_active:boolean};
type Permit={id:string;organization_id:string;vehicle_id:string;space_id?:string|null;valid_from:string;valid_to?:string|null;status:string};
type ParkingSession={id:string;organization_id:string;vehicle_id:string;space_id:string;permit_id:string;invoice_id?:string|null;entry_at:string;exit_at?:string|null;hourly_rate_snapshot_usd:number;billable_hours:number;fee_amount_usd:number;status:string};
type ParkingEvent={id:string;session_id:string;actor_user_id:string;event_type:string;note?:string|null;created_at:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
const statusLabels:Record<string,string>={AVAILABLE:"可用",OCCUPIED:"使用中",MAINTENANCE:"维护中",INACTIVE:"停用",ACTIVE:"有效",REVOKED:"已撤销",IN_PARKING:"停车中",COMPLETED:"已离场"};
const eventLabels:Record<string,string>={ENTRY:"车辆入场",EXIT:"车辆离场"};

export function ParkingManagementPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const role=session?.kind==="tenant"?session.role:"";
  const canManage=["TENANT_OWNER","TENANT_ADMIN","PROPERTY_MANAGER"].includes(role);
  const canOperate=!!role&&role!=="VIEWER";
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [people,setPeople]=useState<Person[]>([]);
  const [spaces,setSpaces]=useState<ParkingSpace[]>([]);
  const [vehicles,setVehicles]=useState<Vehicle[]>([]);
  const [permits,setPermits]=useState<Permit[]>([]);
  const [sessions,setSessions]=useState<ParkingSession[]>([]);
  const [events,setEvents]=useState<ParkingEvent[]>([]);
  const [selectedSessionId,setSelectedSessionId]=useState("");
  const [organizationId,setOrganizationId]=useState("");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [spaceCode,setSpaceCode]=useState("");
  const [spaceLocation,setSpaceLocation]=useState("");
  const [hourlyRate,setHourlyRate]=useState("2.50");
  const [vehiclePersonId,setVehiclePersonId]=useState("");
  const [plateNumber,setPlateNumber]=useState("");
  const [vehicleType,setVehicleType]=useState("CAR");
  const [makeModel,setMakeModel]=useState("");
  const [permitVehicleId,setPermitVehicleId]=useState("");
  const [permitSpaceId,setPermitSpaceId]=useState("");
  const [validFrom,setValidFrom]=useState(()=>new Date(Date.now()-60000).toISOString().slice(0,16));
  const [validTo,setValidTo]=useState(()=>new Date(Date.now()+30*86400000).toISOString().slice(0,16));
  const [entryVehicleId,setEntryVehicleId]=useState("");
  const [entrySpaceId,setEntrySpaceId]=useState("");

  const vehicleById=useMemo(()=>Object.fromEntries(vehicles.map(x=>[x.id,x])),[vehicles]);
  const spaceById=useMemo(()=>Object.fromEntries(spaces.map(x=>[x.id,x])),[spaces]);
  const orgPeople=people.filter(x=>x.is_active&&x.organization_id===organizationId);
  const orgSpaces=spaces.filter(x=>x.organization_id===organizationId);
  const orgVehicles=vehicles.filter(x=>x.organization_id===organizationId&&x.is_active);
  const orgPermits=permits.filter(x=>x.organization_id===organizationId);
  const orgSessions=sessions.filter(x=>x.organization_id===organizationId);

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,persons,spaceRows,vehicleRows,permitRows,sessionResult]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Person[]>("/persons",token),
      apiRequest<ParkingSpace[]>("/parking/spaces",token),
      apiRequest<Vehicle[]>("/parking/vehicles",token),
      apiRequest<Permit[]>("/parking/permits",token),
      apiRequest<{items:ParkingSession[];total:number}>("/parking/sessions?limit=100",token),
    ]);
    setOrganizations(orgs);setPeople(persons);setSpaces(spaceRows);setVehicles(vehicleRows);setPermits(permitRows);setSessions(sessionResult.items);
    setOrganizationId(current=>orgs.some(x=>x.id===current)?current:orgs[0]?.id||"");
    setSelectedSessionId(current=>sessionResult.items.some(x=>x.id===current)?current:sessionResult.items[0]?.id||"");
  },[token]);

  const loadEvents=useCallback(async(id:string)=>{
    if(!id)return;
    const rows=await apiRequest<ParkingEvent[]>("/parking/sessions/"+id+"/events",token);
    setEvents(rows);
  },[token]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);
  useEffect(()=>{if(selectedSessionId)loadEvents(selectedSessionId).catch(e=>setError(errorMessage(e)));else setEvents([]);},[selectedSessionId,loadEvents]);

  async function refresh(message?:string){
    await loadData();
    if(selectedSessionId)await loadEvents(selectedSessionId);
    if(message)setNotice(message);
  }

  function createSpace(event:FormEvent){
    event.preventDefault();if(!organizationId||spaceCode.trim().length<1){setError("请选择组织并填写停车位编号。");return;}
    setBusy("space");setError("");setNotice("");
    apiRequest<ParkingSpace>("/parking/spaces",token,{method:"POST",body:JSON.stringify({
      organization_id:organizationId,space_code:spaceCode.trim(),location:spaceLocation.trim()||null,hourly_rate_usd:Number(hourlyRate),
    })}).then(async()=>{setSpaceCode("");setSpaceLocation("");await refresh("停车位已创建。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  function createVehicle(event:FormEvent){
    event.preventDefault();if(!organizationId||plateNumber.trim().length<2){setError("请选择组织并填写有效车牌。");return;}
    setBusy("vehicle");setError("");setNotice("");
    apiRequest<Vehicle>("/parking/vehicles",token,{method:"POST",body:JSON.stringify({
      organization_id:organizationId,person_id:vehiclePersonId||null,plate_number:plateNumber.trim(),vehicle_type:vehicleType,make_model:makeModel.trim()||null,
    })}).then(async()=>{setPlateNumber("");setMakeModel("");setVehiclePersonId("");await refresh("车辆档案已登记。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  function createPermit(event:FormEvent){
    event.preventDefault();if(!permitVehicleId||!validFrom){setError("请选择车辆和停车许可生效时间。");return;}
    setBusy("permit");setError("");setNotice("");
    apiRequest<Permit>("/parking/permits",token,{method:"POST",body:JSON.stringify({
      vehicle_id:permitVehicleId,space_id:permitSpaceId||null,valid_from:new Date(validFrom).toISOString(),valid_to:validTo?new Date(validTo).toISOString():null,
    })}).then(async()=>{setPermitVehicleId("");setPermitSpaceId("");await refresh("停车许可已签发。");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function entry(event:FormEvent){
    event.preventDefault();if(!entryVehicleId||!entrySpaceId){setError("请选择车辆和停车位。");return;}
    setBusy("entry");setError("");setNotice("");
    try{const result=await apiRequest<ParkingSession>("/parking/entry",token,{method:"POST",body:JSON.stringify({vehicle_id:entryVehicleId,space_id:entrySpaceId})});setEntryVehicleId("");setEntrySpaceId("");setSelectedSessionId(result.id);await refresh("车辆已登记入场。");await loadEvents(result.id);}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function exit(record:ParkingSession){
    setBusy(record.id);setError("");setNotice("");
    try{const result=await apiRequest<ParkingSession>("/parking/sessions/"+record.id+"/exit",token,{method:"POST",body:JSON.stringify({})});await refresh("车辆已离场，停车费 USD "+Number(result.fee_amount_usd).toFixed(2)+"，账单 "+(result.invoice_id||"无费用")+"。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function changeSpaceStatus(space:ParkingSpace,status:string){
    setBusy(space.id);setError("");setNotice("");
    try{await apiRequest("/parking/spaces/"+space.id+"/status",token,{method:"POST",body:JSON.stringify({status})});await refresh("停车位状态已更新。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  return <div className="page-stack parking-management-page">
    <div className="page-heading"><div><span className="eyebrow">PARKING MANAGEMENT</span><h1>停车管理</h1><p>停车位、车辆档案、停车许可、车辆进出场和停车费用账单。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);refresh().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    <section className="panel"><div className="panel-heading"><h2>组织范围</h2></div><label className="parking-org-select">当前组织<select value={organizationId} onChange={e=>setOrganizationId(e.target.value)}><option value="">选择组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></section>
    {canManage&&<div className="parking-admin-grid">
      <section className="panel"><div className="panel-heading"><h2><Warehouse size={18}/>停车位登记</h2></div><form className="parking-form" onSubmit={createSpace}><label>编号<input value={spaceCode} onChange={e=>setSpaceCode(e.target.value)} required/></label><label>位置<input value={spaceLocation} onChange={e=>setSpaceLocation(e.target.value)}/></label><label>小时费率 USD<input type="number" min="0" step="0.01" value={hourlyRate} onChange={e=>setHourlyRate(e.target.value)}/></label><button className="button button-primary" disabled={!!busy||!organizationId}>创建停车位</button></form></section>
      <section className="panel"><div className="panel-heading"><h2><CarFront size={18}/>车辆登记</h2></div><form className="parking-form" onSubmit={createVehicle}><label>车牌<input value={plateNumber} onChange={e=>setPlateNumber(e.target.value)} required/></label><label>所有人<select value={vehiclePersonId} onChange={e=>setVehiclePersonId(e.target.value)}><option value="">未关联人员</option>{orgPeople.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>车辆类型<select value={vehicleType} onChange={e=>setVehicleType(e.target.value)}><option value="CAR">汽车</option><option value="MOTORCYCLE">摩托车</option><option value="TRUCK">货车</option><option value="OTHER">其他</option></select></label><label>品牌/型号<input value={makeModel} onChange={e=>setMakeModel(e.target.value)}/></label><button className="button button-primary" disabled={!!busy||!organizationId}>登记车辆</button></form></section>
      <section className="panel"><div className="panel-heading"><h2><Ticket size={18}/>签发停车许可</h2></div><form className="parking-form" onSubmit={createPermit}><label>车辆<select value={permitVehicleId} onChange={e=>setPermitVehicleId(e.target.value)}><option value="">选择车辆</option>{orgVehicles.map(x=><option key={x.id} value={x.id}>{x.plate_number}</option>)}</select></label><label>指定停车位（可选）<select value={permitSpaceId} onChange={e=>setPermitSpaceId(e.target.value)}><option value="">任意可用车位</option>{orgSpaces.filter(x=>x.status==="AVAILABLE").map(x=><option key={x.id} value={x.id}>{x.space_code}</option>)}</select></label><label>生效时间<input type="datetime-local" value={validFrom} onChange={e=>setValidFrom(e.target.value)}/></label><label>失效时间<input type="datetime-local" value={validTo} onChange={e=>setValidTo(e.target.value)}/></label><button className="button button-primary" disabled={!!busy||!permitVehicleId}>签发许可</button></form></section>
    </div>}
    {canOperate&&<section className="panel"><div className="panel-heading"><h2><LogIn size={18}/>车辆入场登记</h2></div><form className="parking-entry-form" onSubmit={entry}><label>车辆<select value={entryVehicleId} onChange={e=>setEntryVehicleId(e.target.value)}><option value="">选择已登记车辆</option>{orgVehicles.map(x=><option key={x.id} value={x.id}>{x.plate_number}</option>)}</select></label><label>停车位<select value={entrySpaceId} onChange={e=>setEntrySpaceId(e.target.value)}><option value="">选择可用停车位</option>{orgSpaces.filter(x=>x.status==="AVAILABLE").map(x=><option key={x.id} value={x.id}>{x.space_code} · USD {Number(x.hourly_rate_usd).toFixed(2)}/小时</option>)}</select></label><button className="button button-primary" disabled={!!busy||!entryVehicleId||!entrySpaceId}>确认入场</button></form></section>}
    <section className="panel"><div className="panel-heading"><h2>停车位清单</h2><span className="muted">{orgSpaces.length} 个</span></div>{loading?<div className="loading">正在加载停车数据…</div>:<div className="table-scroll"><table className="parking-table"><thead><tr><th>停车位</th><th>位置</th><th>小时费率</th><th>状态</th><th>操作</th></tr></thead><tbody>{orgSpaces.map(x=><tr key={x.id}><td>{x.space_code}</td><td>{x.location||"—"}</td><td>USD {Number(x.hourly_rate_usd).toFixed(2)}</td><td>{statusLabels[x.status]||x.status}</td><td>{canManage&&x.status!=="OCCUPIED"?<select value={x.status} onChange={e=>void changeSpaceStatus(x,e.target.value)} disabled={!!busy}><option value="AVAILABLE">可用</option><option value="MAINTENANCE">维护中</option><option value="INACTIVE">停用</option></select>:"—"}</td></tr>)}{orgSpaces.length===0&&<tr><td colSpan={5} className="empty-cell">暂无停车位。</td></tr>}</tbody></table></div>}</section>
    <section className="panel"><div className="panel-heading"><h2>车辆与许可</h2><span className="muted">{orgVehicles.length} 辆 · {orgPermits.length} 张许可</span></div><div className="table-scroll"><table className="parking-table"><thead><tr><th>车牌</th><th>车辆</th><th>所有人</th><th>许可</th><th>指定车位</th></tr></thead><tbody>{orgVehicles.map(v=>{const permit=orgPermits.find(p=>p.vehicle_id===v.id&&p.status==="ACTIVE");return <tr key={v.id}><td>{v.plate_number}</td><td>{v.make_model||v.vehicle_type}</td><td>{people.find(p=>p.id===v.person_id)?.name||"—"}</td><td>{permit?statusLabels[permit.status]:"无有效许可"}</td><td>{permit?.space_id?spaceById[permit.space_id]?.space_code||"—":"任意可用位"}</td></tr>;})}{orgVehicles.length===0&&<tr><td colSpan={5} className="empty-cell">暂无车辆档案。</td></tr>}</tbody></table></div></section>
    <section className="panel"><div className="panel-heading"><h2>车辆进出场记录</h2><span className="muted">{orgSessions.length} 条</span></div><div className="table-scroll"><table className="parking-table"><thead><tr><th>车牌</th><th>停车位</th><th>入场</th><th>离场</th><th>费用</th><th>状态/账单</th><th>操作</th></tr></thead><tbody>{orgSessions.map(x=><tr key={x.id} className={selectedSessionId===x.id?"selected-row":""} onClick={()=>setSelectedSessionId(x.id)}><td>{vehicleById[x.vehicle_id]?.plate_number||x.vehicle_id}</td><td>{spaceById[x.space_id]?.space_code||x.space_id}</td><td>{new Date(x.entry_at).toLocaleString()}</td><td>{x.exit_at?new Date(x.exit_at).toLocaleString():"—"}</td><td>USD {Number(x.fee_amount_usd).toFixed(2)}</td><td>{statusLabels[x.status]||x.status}<small>{x.invoice_id?"账单 "+x.invoice_id.slice(0,8):""}</small></td><td onClick={e=>e.stopPropagation()}>{canOperate&&x.status==="IN_PARKING"?<button className="button button-primary button-small" disabled={!!busy} onClick={()=>void exit(x)}><LogOut size={13}/>离场结算</button>:"—"}</td></tr>)}{orgSessions.length===0&&<tr><td colSpan={7} className="empty-cell">暂无进出场记录。</td></tr>}</tbody></table></div></section>
    {selectedSessionId&&<section className="panel"><div className="panel-heading"><h2>进出场审计事件</h2><span className="muted">{events.length} 条</span></div><ol className="parking-timeline">{events.map(x=><li key={x.id}><strong>{eventLabels[x.event_type]||x.event_type}</strong><span>{x.note||"—"}</span><time>{new Date(x.created_at).toLocaleString()}</time></li>)}</ol></section>}
    {!canOperate&&<div className="notice">当前角色为只读权限，不能办理车辆入场或离场。</div>}
  </div>;
}
