import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { FileText, UserRound, Users, RefreshCw, Plus, ReceiptText } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization = { id: string; name: string; org_type: string };
type Building = { id: string; organization_id: string; name: string };
type Room = { id: string; building_id: string; code: string; status: string; monthly_rent: number };
type Person = { id: string; name: string; phone?: string | null; id_number?: string | null; person_type: string; organization_id?: string | null; is_active: boolean };
type Contract = { id: string; room_id: string; person_id: string; start_date: string; end_date?: string | null; monthly_rent: number; deposit: number; status: string };
type Invoice = { id: string; invoice_type: string; room_id?: string | null; person_id?: string | null; period?: string | null; amount_usd: number; paid_amount_usd: number; status: string; due_date?: string | null };
function errorMessage(error: unknown) { return error instanceof Error ? error.message : "操作失败，请检查服务状态"; }
function today() { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset()*60000).toISOString().slice(0,10); }
const personLabels: Record<string,string> = { tenant:"住户", dorm_resident:"宿舍居住人员", staff:"物业员工", employee:"企业员工" };
const contractLabels: Record<string,string> = { active:"有效", terminated:"已终止", expired:"已到期" };
const invoiceLabels: Record<string,string> = { pending:"待支付", partially_paid:"部分支付", paid:"已支付", overdue:"逾期", cancelled:"已取消" };

export function PeopleContractsPage() {
  const { session } = useAuth();
  const token = session?.kind === "tenant" ? session.token : "";
  const canManage = session?.kind === "tenant" && ["TENANT_OWNER", "TENANT_ADMIN"].includes(session.role);
  const [organizations,setOrganizations] = useState<Organization[]>([]);
  const [buildings,setBuildings] = useState<Building[]>([]);
  const [rooms,setRooms] = useState<Room[]>([]);
  const [people,setPeople] = useState<Person[]>([]);
  const [contracts,setContracts] = useState<Contract[]>([]);
  const [invoices,setInvoices] = useState<Invoice[]>([]);
  const [organizationId,setOrganizationId] = useState("");
  const [loading,setLoading] = useState(true);
  const [busy,setBusy] = useState("");
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");

  const [personName,setPersonName] = useState("");
  const [personPhone,setPersonPhone] = useState("");
  const [personIdNumber,setPersonIdNumber] = useState("");
  const [personType,setPersonType] = useState("tenant");
  const [contractRoom,setContractRoom] = useState("");
  const [contractPerson,setContractPerson] = useState("");
  const [contractStart,setContractStart] = useState(today());
  const [contractEnd,setContractEnd] = useState("");
  const [contractRent,setContractRent] = useState("0");
  const [contractDeposit,setContractDeposit] = useState("0");
  const [invoiceContract,setInvoiceContract] = useState("");
  const [invoicePeriod,setInvoicePeriod] = useState(() => today().slice(0,7));
  const [invoiceDue,setInvoiceDue] = useState("");

  const buildingById = useMemo(() => Object.fromEntries(buildings.map(x => [x.id,x])),[buildings]);
  const roomById = useMemo(() => Object.fromEntries(rooms.map(x => [x.id,x])),[rooms]);
  const personById = useMemo(() => Object.fromEntries(people.map(x => [x.id,x])),[people]);
  const organizationRooms = useMemo(() => rooms.filter(x => buildingById[x.building_id]?.organization_id === organizationId),[rooms,buildingById,organizationId]);
  const organizationPeople = useMemo(() => people.filter(x => x.organization_id === organizationId && x.is_active && x.person_type !== "employee"),[people,organizationId]);
  const organizationContracts = useMemo(() => contracts.filter(x => organizationRooms.some(r => r.id === x.room_id)),[contracts,organizationRooms]);

  const loadData = useCallback(async () => {
    if (!token) return;
    const [orgs,bldgs,units,persons,leases,bills] = await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Building[]>("/buildings",token),
      apiRequest<Room[]>("/rooms",token),
      apiRequest<Person[]>("/persons",token),
      apiRequest<Contract[]>("/contracts",token),
      apiRequest<Invoice[]>("/invoices",token),
    ]);
    setOrganizations(orgs); setBuildings(bldgs); setRooms(units); setPeople(persons); setContracts(leases); setInvoices(bills);
    setOrganizationId(current => orgs.some(x => x.id === current) ? current : orgs[0]?.id || "");
  },[token]);

  useEffect(() => {
    let active = true;
    loadData().catch(e => { if(active) setError(errorMessage(e)); }).finally(() => { if(active) setLoading(false); });
    return () => { active = false; };
  },[loadData]);

  async function perform(key:string,request:()=>Promise<unknown>,success:string,reset:()=>void) {
    setBusy(key); setError(""); setNotice("");
    try { await request(); reset(); await loadData(); setNotice(success); }
    catch(e) { setError(errorMessage(e)); }
    finally { setBusy(""); }
  }

  function createPerson(event:FormEvent) {
    event.preventDefault();
    if(!organizationId) return;
    void perform("person",()=>apiRequest("/persons",token,{method:"POST",body:JSON.stringify({
      name:personName.trim(),phone:personPhone.trim()||null,id_number:personIdNumber.trim()||null,
      person_type:personType,organization_id:organizationId,is_active:true,
    })}),"人员档案已创建。",()=>{setPersonName("");setPersonPhone("");setPersonIdNumber("");});
  }

  function createContract(event:FormEvent) {
    event.preventDefault();
    const rent=Number(contractRent),deposit=Number(contractDeposit);
    if(!contractRoom||!contractPerson||!Number.isFinite(rent)||rent<0||!Number.isFinite(deposit)||deposit<0) {
      setError("请选择房间和人员，租金与押金必须是非负金额。"); return;
    }
    void perform("contract",()=>apiRequest("/contracts",token,{method:"POST",body:JSON.stringify({
      room_id:contractRoom,person_id:contractPerson,start_date:contractStart,end_date:contractEnd||null,
      monthly_rent:rent,deposit,
    })}),"租赁合同已创建，房间状态已由后端更新。",()=>{setContractRoom("");setContractPerson("");setContractEnd("");});
  }

  async function terminateContract(contract:Contract) {
    if(!window.confirm("确认终止该合同？后端将执行合同状态和房间状态更新。")) return;
    await perform(contract.id,()=>apiRequest(`/contracts/${contract.id}/terminate`,token,{method:"POST"}),"合同已终止。",()=>{});
  }

  function createRentInvoice(event:FormEvent) {
    event.preventDefault();
    if(!invoiceContract||!/^\d{4}-\d{2}$/.test(invoicePeriod)) { setError("请选择有效合同并使用 YYYY-MM 账期。"); return; }
    void perform("invoice",()=>apiRequest("/invoices/rent",token,{method:"POST",body:JSON.stringify({
      contract_id:invoiceContract,period:invoicePeriod,due_date:invoiceDue||null,
    })}),"租金账单已生成。",()=>{setInvoiceDue("");});
  }

  async function deactivatePerson(person:Person) {
    if(!window.confirm(`确认停用人员「${person.name}」？`)) return;
    await perform(person.id,()=>apiRequest(`/persons/${person.id}`,token,{method:"DELETE"}),"人员已停用。",()=>{});
  }

  return <div className="page-stack people-contracts-page">
    <div className="page-heading"><div><span className="eyebrow">PEOPLE & CONTRACTS</span><h1>人员与租赁合同</h1><p>维护住户档案、租赁合同、合同终止和租金账单。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);loadData().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    <section className="panel"><div className="panel-heading"><h2><Users size={18}/>组织范围</h2></div><label className="people-org-filter">当前组织<select value={organizationId} onChange={e=>{setOrganizationId(e.target.value);setContractRoom("");setContractPerson("");}}><option value="">请选择组织</option>{organizations.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label></section>
    {canManage&&<div className="people-forms-grid">
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>新增人员档案</h2></div><form className="people-form" onSubmit={createPerson}>
        <label>姓名<input value={personName} onChange={e=>setPersonName(e.target.value)} required maxLength={100}/></label>
        <label>人员类型<select value={personType} onChange={e=>setPersonType(e.target.value)}><option value="tenant">住户</option><option value="dorm_resident">宿舍居住人员</option><option value="staff">物业员工</option></select></label>
        <label>联系电话<input value={personPhone} onChange={e=>setPersonPhone(e.target.value)} maxLength={50}/></label>
        <label>证件号码<input value={personIdNumber} onChange={e=>setPersonIdNumber(e.target.value)} maxLength={50}/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!organizationId||!personName.trim()}>{busy==="person"?"保存中…":"创建人员"}</button>
        <small>企业员工请通过“公司宿舍/员工建档”流程创建，避免绕过 EmployeeProfile 和离职联动。</small>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>创建租赁合同</h2></div><form className="people-form" onSubmit={createContract}>
        <label>房间/单元<select value={contractRoom} onChange={e=>{setContractRoom(e.target.value);const room=roomById[e.target.value];setContractRent(String(room?.monthly_rent??0));}} required><option value="">选择房间</option>{organizationRooms.filter(x=>x.status.toLowerCase()==="vacant").map(x=><option key={x.id} value={x.id}>{x.code}</option>)}</select></label>
        <label>承租人<select value={contractPerson} onChange={e=>setContractPerson(e.target.value)} required><option value="">选择人员</option>{organizationPeople.map(x=><option key={x.id} value={x.id}>{x.name} · {personLabels[x.person_type]||x.person_type}</option>)}</select></label>
        <div className="people-inline-fields"><label>开始日期<input type="date" value={contractStart} onChange={e=>setContractStart(e.target.value)} required/></label><label>结束日期<input type="date" value={contractEnd} onChange={e=>setContractEnd(e.target.value)}/></label></div>
        <div className="people-inline-fields"><label>月租（USD）<input type="number" min="0" step="0.01" value={contractRent} onChange={e=>setContractRent(e.target.value)} required/></label><label>押金（USD）<input type="number" min="0" step="0.01" value={contractDeposit} onChange={e=>setContractDeposit(e.target.value)} required/></label></div>
        <button className="button button-primary" type="submit" disabled={!!busy||!contractRoom||!contractPerson}>{busy==="contract"?"保存中…":"创建合同"}</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><ReceiptText size={18}/>生成租金账单</h2></div><form className="people-form" onSubmit={createRentInvoice}>
        <label>有效合同<select value={invoiceContract} onChange={e=>setInvoiceContract(e.target.value)} required><option value="">选择合同</option>{organizationContracts.filter(x=>x.status.toLowerCase()==="active").map(x=><option key={x.id} value={x.id}>{roomById[x.room_id]?.code||x.room_id} · {personById[x.person_id]?.name||x.person_id}</option>)}</select></label>
        <label>账期（YYYY-MM）<input type="month" value={invoicePeriod} onChange={e=>setInvoicePeriod(e.target.value)} required/></label>
        <label>到期日<input type="date" value={invoiceDue} onChange={e=>setInvoiceDue(e.target.value)}/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!invoiceContract}>{busy==="invoice"?"生成中…":"生成租金账单"}</button>
      </form></section>
    </div>}
    <section className="panel"><div className="panel-heading"><h2><UserRound size={18}/>人员清单</h2><span className="muted">{people.filter(x=>x.organization_id===organizationId).length} 人</span></div>
      {loading?<div className="loading">正在加载人员…</div>:<div className="table-scroll"><table className="people-table"><thead><tr><th>姓名</th><th>类型</th><th>电话</th><th>证件号码</th><th>状态</th><th>操作</th></tr></thead><tbody>{people.filter(x=>x.organization_id===organizationId).map(person=><tr key={person.id}><td>{person.name}</td><td>{personLabels[person.person_type]||person.person_type}</td><td>{person.phone||"—"}</td><td>{person.id_number||"—"}</td><td>{person.is_active?"正常":"已停用"}</td><td>{canManage&&person.is_active&&person.person_type!=="employee"?<button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void deactivatePerson(person)}>停用</button>:"—"}</td></tr>)}{people.filter(x=>x.organization_id===organizationId).length===0&&<tr><td colSpan={6} className="empty-cell">当前组织暂无人员档案。</td></tr>}</tbody></table></div>}
    </section>
    <section className="panel"><div className="panel-heading"><h2><FileText size={18}/>租赁合同</h2><span className="muted">{organizationContracts.length} 份</span></div><div className="table-scroll"><table className="people-table"><thead><tr><th>房间</th><th>承租人</th><th>起止日期</th><th>月租</th><th>押金</th><th>状态</th><th>操作</th></tr></thead><tbody>{organizationContracts.map(contract=><tr key={contract.id}><td>{roomById[contract.room_id]?.code||contract.room_id}</td><td>{personById[contract.person_id]?.name||contract.person_id}</td><td>{contract.start_date} – {contract.end_date||"无固定结束日"}</td><td>{Number(contract.monthly_rent).toFixed(2)}</td><td>{Number(contract.deposit).toFixed(2)}</td><td>{contractLabels[contract.status.toLowerCase()]||contract.status}</td><td>{canManage&&contract.status.toLowerCase()==="active"?<button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void terminateContract(contract)}>终止合同</button>:"—"}</td></tr>)}{organizationContracts.length===0&&<tr><td colSpan={7} className="empty-cell">当前组织暂无合同。</td></tr>}</tbody></table></div></section>
    <section className="panel"><div className="panel-heading"><h2><ReceiptText size={18}/>租金及其他账单</h2><span className="muted">{invoices.filter(x=>x.room_id&&organizationRooms.some(r=>r.id===x.room_id)||x.person_id&&organizationPeople.some(p=>p.id===x.person_id)).length} 条</span></div><div className="table-scroll"><table className="people-table"><thead><tr><th>账单编号</th><th>类型</th><th>关联对象</th><th>账期</th><th>金额</th><th>已支付</th><th>状态</th><th>到期日</th></tr></thead><tbody>{invoices.filter(x=>x.room_id&&organizationRooms.some(r=>r.id===x.room_id)||x.person_id&&organizationPeople.some(p=>p.id===x.person_id)).map(invoice=><tr key={invoice.id}><td>{invoice.id.slice(0,12)}</td><td>{invoice.invoice_type}</td><td>{invoice.room_id?roomById[invoice.room_id]?.code:personById[invoice.person_id||""]?.name||"—"}</td><td>{invoice.period||"—"}</td><td>{Number(invoice.amount_usd).toFixed(2)}</td><td>{Number(invoice.paid_amount_usd).toFixed(2)}</td><td>{invoiceLabels[invoice.status.toLowerCase()]||invoice.status}</td><td>{invoice.due_date||"—"}</td></tr>)}{invoices.filter(x=>x.room_id&&organizationRooms.some(r=>r.id===x.room_id)||x.person_id&&organizationPeople.some(p=>p.id===x.person_id)).length===0&&<tr><td colSpan={8} className="empty-cell">当前组织暂无账单。</td></tr>}</tbody></table></div></section>
    <div className="notice">员工离职必须通过员工住宿模块办理，通用人员停用不会绕过住宿结束、门禁撤权和离职审计。合同和账单操作均由后端按组织范围再次授权。</div>
  </div>;
}
