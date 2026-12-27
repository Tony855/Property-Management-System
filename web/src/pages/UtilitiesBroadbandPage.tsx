import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Activity, Droplets, Gauge, Wifi, Plus, RefreshCw, ReceiptText } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization = { id:string; name:string };
type Building = { id:string; organization_id:string; name:string };
type Room = { id:string; building_id:string; code:string; status:string };
type Meter = { id:string; room_id:string; meter_type:string; meter_no?:string|null; unit_price:number; last_reading:number };
type Reading = { id:string; meter_id:string; reading_date:string; reading_value:number; consumption:number; amount:number; invoice_id?:string|null };
type Plan = { id:string; name:string; bandwidth_mbps:number; monthly_price:number };
type Subscription = { id:string; room_id:string; plan_id:string; start_date:string; paid_until:string; is_active:boolean };
type Invoice = { id:string; invoice_type:string; room_id?:string|null; period?:string|null; amount_usd:number; paid_amount_usd:number; status:string; due_date?:string|null };
type BroadbandStatus = { id:string; paid_until:string; is_active:boolean; expired:boolean };
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
function today(){const d=new Date();return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);}
const meterLabels:Record<string,string>={water:"水表",electricity:"电表"};
const invoiceLabels:Record<string,string>={pending:"待支付",partially_paid:"部分支付",paid:"已支付",overdue:"逾期",cancelled:"已取消"};

export function UtilitiesBroadbandPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const canManage=session?.kind==="tenant"&&["TENANT_OWNER","TENANT_ADMIN"].includes(session.role);
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [buildings,setBuildings]=useState<Building[]>([]);
  const [rooms,setRooms]=useState<Room[]>([]);
  const [meters,setMeters]=useState<Meter[]>([]);
  const [readings,setReadings]=useState<Reading[]>([]);
  const [plans,setPlans]=useState<Plan[]>([]);
  const [subscriptions,setSubscriptions]=useState<Subscription[]>([]);
  const [invoices,setInvoices]=useState<Invoice[]>([]);
  const [orgId,setOrgId]=useState("");
  const [statusBySubscription,setStatusBySubscription]=useState<Record<string,BroadbandStatus>>({});
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  const [meterRoom,setMeterRoom]=useState("");
  const [meterType,setMeterType]=useState("water");
  const [meterNo,setMeterNo]=useState("");
  const [unitPrice,setUnitPrice]=useState("0");
  const [initialReading,setInitialReading]=useState("0");
  const [readingMeter,setReadingMeter]=useState("");
  const [readingDate,setReadingDate]=useState(today());
  const [readingValue,setReadingValue]=useState("");
  const [planName,setPlanName]=useState("");
  const [bandwidth,setBandwidth]=useState("100");
  const [monthlyPrice,setMonthlyPrice]=useState("10");
  const [subRoom,setSubRoom]=useState("");
  const [subPlan,setSubPlan]=useState("");
  const [subStart,setSubStart]=useState(today());
  const [renewMonths,setRenewMonths]=useState<Record<string,string>>({});

  const buildingById=useMemo(()=>Object.fromEntries(buildings.map(x=>[x.id,x])),[buildings]);
  const roomById=useMemo(()=>Object.fromEntries(rooms.map(x=>[x.id,x])),[rooms]);
  const planById=useMemo(()=>Object.fromEntries(plans.map(x=>[x.id,x])),[plans]);
  const orgRooms=useMemo(()=>rooms.filter(x=>buildingById[x.building_id]?.organization_id===orgId),[rooms,buildingById,orgId]);
  const roomIds=useMemo(()=>new Set(orgRooms.map(x=>x.id)),[orgRooms]);
  const orgMeters=useMemo(()=>meters.filter(x=>roomIds.has(x.room_id)),[meters,roomIds]);
  const meterIds=useMemo(()=>new Set(orgMeters.map(x=>x.id)),[orgMeters]);
  const orgReadings=useMemo(()=>readings.filter(x=>meterIds.has(x.meter_id)),[readings,meterIds]);
  const orgSubs=useMemo(()=>subscriptions.filter(x=>roomIds.has(x.room_id)),[subscriptions,roomIds]);
  const orgInvoices=useMemo(()=>invoices.filter(x=>x.room_id&&roomIds.has(x.room_id)&&["water","electricity","broadband"].includes(x.invoice_type.toLowerCase())),[invoices,roomIds]);

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,bldgs,units,meterRows,readingRows,planRows,subRows,billRows]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Building[]>("/buildings",token),
      apiRequest<Room[]>("/rooms",token),
      apiRequest<Meter[]>("/utilities/meters",token),
      apiRequest<Reading[]>("/utilities/readings",token),
      apiRequest<Plan[]>("/broadband/plans",token),
      apiRequest<Subscription[]>("/broadband/subscriptions",token),
      apiRequest<Invoice[]>("/invoices",token),
    ]);
    setOrganizations(orgs);setBuildings(bldgs);setRooms(units);setMeters(meterRows);setReadings(readingRows);
    setPlans(planRows);setSubscriptions(subRows);setInvoices(billRows);
    setOrgId(current=>orgs.some(x=>x.id===current)?current:orgs[0]?.id||"");
  },[token]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);

  async function perform(key:string,request:()=>Promise<unknown>,success:string,reset:()=>void){
    setBusy(key);setError("");setNotice("");
    try{await request();reset();await loadData();setNotice(success);}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  function createMeter(event:FormEvent){
    event.preventDefault();
    const price=Number(unitPrice),initial=Number(initialReading);
    if(!meterRoom||!Number.isFinite(price)||price<0||!Number.isFinite(initial)||initial<0){setError("请选择房间，并输入非负的单价和初始读数。");return;}
    void perform("meter",()=>apiRequest("/utilities/meters",token,{method:"POST",body:JSON.stringify({
      room_id:meterRoom,meter_type:meterType,meter_no:meterNo.trim()||null,unit_price:price,last_reading:initial,
    })}),"水电表已登记。",()=>{setMeterNo("");setUnitPrice("0");setInitialReading("0");});
  }

  function submitReading(event:FormEvent){
    event.preventDefault();const value=Number(readingValue);
    if(!readingMeter||!Number.isFinite(value)||value<0){setError("请选择水电表并输入有效读数。");return;}
    void perform("reading",()=>apiRequest("/utilities/readings",token,{method:"POST",body:JSON.stringify({
      meter_id:readingMeter,reading_date:readingDate,reading_value:value,
    })}),"读数已提交，后端已计算用量、费用并生成对应账单。",()=>{setReadingValue("");});
  }

  function createPlan(event:FormEvent){
    event.preventDefault();const speed=Number(bandwidth),price=Number(monthlyPrice);
    if(!Number.isInteger(speed)||speed<1||!Number.isFinite(price)||price<0){setError("带宽必须为正整数，月费不能小于 0。");return;}
    void perform("plan",()=>apiRequest("/broadband/plans",token,{method:"POST",body:JSON.stringify({
      name:planName.trim(),bandwidth_mbps:speed,monthly_price:price,
    })}),"宽带套餐已创建。",()=>{setPlanName("");});
  }

  function subscribe(event:FormEvent){
    event.preventDefault();
    if(!subRoom||!subPlan){setError("请选择房间和宽带套餐。");return;}
    void perform("subscribe",()=>apiRequest("/broadband/subscriptions",token,{method:"POST",body:JSON.stringify({
      room_id:subRoom,plan_id:subPlan,start_date:subStart,
    })}),"宽带订阅已创建，需生成续费账单并完成付款后才会激活。",()=>{setSubRoom("");setSubPlan("");});
  }

  async function renew(subscription:Subscription){
    const months=Number(renewMonths[subscription.id]||"1");
    if(!Number.isInteger(months)||months<1){setError("续费月数必须是大于等于 1 的整数。");return;}
    await perform(subscription.id,()=>apiRequest(`/broadband/subscriptions/${subscription.id}/renew`,token,{method:"POST",body:JSON.stringify({months})}),"续费账单已生成；付款完成前不会延长有效期。",()=>{});
  }

  async function checkStatus(subscription:Subscription){
    setBusy(subscription.id);setError("");
    try{const result=await apiRequest<BroadbandStatus>(`/broadband/subscriptions/${subscription.id}/status`,token);setStatusBySubscription(v=>({...v,[subscription.id]:result}));}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  return <div className="page-stack utilities-broadband-page">
    <div className="page-heading"><div><span className="eyebrow">UTILITIES & BROADBAND</span><h1>水电与宽带预付费</h1><p>管理水电表、读数计费、宽带套餐、订阅和续费。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);loadData().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    <section className="panel"><div className="panel-heading"><h2><Activity size={18}/>组织范围</h2></div><label className="utility-org-filter">当前组织<select value={orgId} onChange={e=>setOrgId(e.target.value)}><option value="">请选择组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></section>
    {canManage&&<div className="utility-forms-grid">
      <section className="panel"><div className="panel-heading"><h2><Gauge size={18}/>登记水电表</h2></div><form className="utility-form" onSubmit={createMeter}>
        <label>房间<select value={meterRoom} onChange={e=>setMeterRoom(e.target.value)} required><option value="">选择房间</option>{orgRooms.map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label>
        <label>表计类型<select value={meterType} onChange={e=>setMeterType(e.target.value)}><option value="water">水表</option><option value="electricity">电表</option></select></label>
        <label>表号<input value={meterNo} onChange={e=>setMeterNo(e.target.value)} maxLength={50}/></label>
        <div className="utility-inline-fields"><label>单价（USD/单位）<input type="number" min="0" step="0.0001" value={unitPrice} onChange={e=>setUnitPrice(e.target.value)}/></label><label>初始读数<input type="number" min="0" step="0.01" value={initialReading} onChange={e=>setInitialReading(e.target.value)}/></label></div>
        <button className="button button-primary" type="submit" disabled={!!busy||!meterRoom}>登记水电表</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Droplets size={18}/>提交水电读数</h2></div><form className="utility-form" onSubmit={submitReading}>
        <label>水电表<select value={readingMeter} onChange={e=>setReadingMeter(e.target.value)} required><option value="">选择水电表</option>{orgMeters.map(x=><option key={x.id} value={x.id}>{meterLabels[x.meter_type.toLowerCase()]||x.meter_type} · {x.meter_no||x.id} · 房间 {roomById[x.room_id]?.code}</option>)}</select></label>
        <div className="utility-inline-fields"><label>读数日期<input type="date" value={readingDate} onChange={e=>setReadingDate(e.target.value)} required/></label><label>本次读数<input type="number" min="0" step="0.01" value={readingValue} onChange={e=>setReadingValue(e.target.value)} required/></label></div>
        <button className="button button-primary" type="submit" disabled={!!busy||!readingMeter||!readingValue}>提交读数并计费</button>
        <small>读数必须按日期递增且不得低于上次读数；后端在同一事务中更新表计、写入读数并生成账单。</small>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Wifi size={18}/>创建宽带套餐</h2></div><form className="utility-form" onSubmit={createPlan}>
        <label>套餐名称<input value={planName} onChange={e=>setPlanName(e.target.value)} required maxLength={100}/></label>
        <div className="utility-inline-fields"><label>带宽（Mbps）<input type="number" min="1" step="1" value={bandwidth} onChange={e=>setBandwidth(e.target.value)}/></label><label>月费（USD）<input type="number" min="0" step="0.01" value={monthlyPrice} onChange={e=>setMonthlyPrice(e.target.value)}/></label></div>
        <button className="button button-primary" type="submit" disabled={!!busy||!planName.trim()}>创建套餐</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>开通宽带订阅</h2></div><form className="utility-form" onSubmit={subscribe}>
        <label>房间<select value={subRoom} onChange={e=>setSubRoom(e.target.value)} required><option value="">选择房间</option>{orgRooms.map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label>
        <label>宽带套餐<select value={subPlan} onChange={e=>setSubPlan(e.target.value)} required><option value="">选择套餐</option>{plans.map(x=><option key={x.id} value={x.id}>{x.name} · {x.bandwidth_mbps} Mbps · ${Number(x.monthly_price).toFixed(2)}/月</option>)}</select></label>
        <label>开通日期<input type="date" value={subStart} onChange={e=>setSubStart(e.target.value)} required/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!subRoom||!subPlan}>创建订阅</button>
        <small>订阅创建后初始为未激活；需要生成续费账单并全额付款后才开始服务。</small>
      </form></section>
    </div>}
    <section className="panel"><div className="panel-heading"><h2><Gauge size={18}/>水电表清单</h2><span className="muted">{orgMeters.length} 块</span></div><div className="table-scroll"><table className="utility-table"><thead><tr><th>房间</th><th>类型</th><th>表号</th><th>单价</th><th>当前读数</th></tr></thead><tbody>{orgMeters.map(x=><tr key={x.id}><td>{roomById[x.room_id]?.code||"—"}</td><td>{meterLabels[x.meter_type.toLowerCase()]||x.meter_type}</td><td>{x.meter_no||"—"}</td><td>{Number(x.unit_price).toFixed(4)}</td><td>{Number(x.last_reading).toFixed(2)}</td></tr>)}{orgMeters.length===0&&<tr><td colSpan={5} className="empty-cell">暂无水电表。</td></tr>}</tbody></table></div></section>
    <section className="panel"><div className="panel-heading"><h2><Droplets size={18}/>水电读数历史</h2><span className="muted">{orgReadings.length} 条</span></div><div className="table-scroll"><table className="utility-table"><thead><tr><th>日期</th><th>房间/表号</th><th>读数</th><th>用量</th><th>金额（USD）</th><th>账单</th></tr></thead><tbody>{orgReadings.map(x=>{const meter=meters.find(m=>m.id===x.meter_id);return <tr key={x.id}><td>{x.reading_date}</td><td>{roomById[meter?.room_id||""]?.code||"—"} / {meter?.meter_no||"—"}</td><td>{Number(x.reading_value).toFixed(2)}</td><td>{Number(x.consumption).toFixed(2)}</td><td>{Number(x.amount).toFixed(2)}</td><td>{x.invoice_id?x.invoice_id.slice(0,12):"—"}</td></tr>;})}{orgReadings.length===0&&<tr><td colSpan={6} className="empty-cell">暂无读数记录。</td></tr>}</tbody></table></div></section>
    <section className="panel"><div className="panel-heading"><h2><Wifi size={18}/>宽带订阅</h2><span className="muted">{orgSubs.length} 条</span></div><div className="table-scroll"><table className="utility-table"><thead><tr><th>房间</th><th>套餐</th><th>开通日</th><th>已付至</th><th>状态</th><th>续费</th><th>操作</th></tr></thead><tbody>{orgSubs.map(sub=>{const status=statusBySubscription[sub.id];return <tr key={sub.id}><td>{roomById[sub.room_id]?.code||"—"}</td><td>{planById[sub.plan_id]?.name||sub.plan_id}</td><td>{sub.start_date}</td><td>{status?.paid_until||sub.paid_until}</td><td>{status?(status.expired?"已到期":status.is_active?"已激活":"未激活"):sub.is_active?"已激活":"未激活/待付款"}</td><td><select aria-label={`续费月数 ${sub.id}`} value={renewMonths[sub.id]||"1"} onChange={e=>setRenewMonths(v=>({...v,[sub.id]:e.target.value}))}><option value="1">1 个月</option><option value="3">3 个月</option><option value="6">6 个月</option><option value="12">12 个月</option></select></td><td><div className="utility-actions"><button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void checkStatus(sub)}>查询状态</button><button className="button button-primary button-small" disabled={!!busy} onClick={()=>void renew(sub)}>生成续费账单</button></div></td></tr>;})}{orgSubs.length===0&&<tr><td colSpan={7} className="empty-cell">暂无宽带订阅。</td></tr>}</tbody></table></div></section>
    <section className="panel"><div className="panel-heading"><h2><ReceiptText size={18}/>水电与宽带账单</h2><span className="muted">{orgInvoices.length} 条</span></div><div className="table-scroll"><table className="utility-table"><thead><tr><th>账单</th><th>类型</th><th>房间</th><th>账期</th><th>金额</th><th>已支付</th><th>状态</th><th>到期日</th></tr></thead><tbody>{orgInvoices.map(x=><tr key={x.id}><td>{x.id.slice(0,12)}</td><td>{x.invoice_type}</td><td>{roomById[x.room_id||""]?.code||"—"}</td><td>{x.period||"—"}</td><td>{Number(x.amount_usd).toFixed(2)}</td><td>{Number(x.paid_amount_usd).toFixed(2)}</td><td>{invoiceLabels[x.status.toLowerCase()]||x.status}</td><td>{x.due_date||"—"}</td></tr>)}{orgInvoices.length===0&&<tr><td colSpan={8} className="empty-cell">暂无水电/宽带账单。</td></tr>}</tbody></table></div></section>
    {!canManage&&<div className="notice">当前账号可查看授权范围内的水电与宽带数据；新增和计费操作需要租户管理员权限。</div>}
    {loading&&<div className="loading">正在加载水电与宽带资料…</div>}
  </div>;
}
