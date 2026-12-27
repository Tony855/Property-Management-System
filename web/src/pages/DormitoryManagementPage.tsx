import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { RefreshCw, Link2, Users, BedDouble, ClipboardCheck, Building2 } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization = { id: string; name: string; org_type: string };
type Building = { id: string; organization_id: string; name: string; code?: string | null };
type Room = { id: string; building_id: string; code: string; status: string };
type Department = { id: string; name: string; code?: string | null };
type Employee = { id: string; person_id: string; name: string; phone?: string | null; employee_no: string; department_id?: string | null; department_name?: string | null; employment_status: string; hired_on: string; left_on?: string | null };
type Bed = { id: string; room_id: string; room_code: string; building_name: string; bed_code: string; status: string; occupied: boolean };
type StayRequest = { id: string; employee_profile_id: string; requested_start_date: string; expected_end_date?: string | null; status: string; request_reason: string };
type Assignment = { id: string; bed_id: string; bed_code: string; employee_profile_id: string; start_date: string; expected_end_date?: string | null; end_date?: string | null; status: string };

function messageOf(error: unknown) { return error instanceof Error ? error.message : "操作失败，请检查服务状态"; }
function localToday() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export function DormitoryManagementPage() {
  const { session } = useAuth();
  const token = session?.kind === "tenant" ? session.token : "";
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [buildings, setBuildings] = useState<Building[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [companyId, setCompanyId] = useState("");
  const [dormitoryId, setDormitoryId] = useState("");
  const [departments, setDepartments] = useState<Department[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [beds, setBeds] = useState<Bed[]>([]);
  const [requests, setRequests] = useState<StayRequest[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [departmentName, setDepartmentName] = useState("");
  const [departmentCode, setDepartmentCode] = useState("");
  const [employeeName, setEmployeeName] = useState("");
  const [employeePhone, setEmployeePhone] = useState("");
  const [employeeNo, setEmployeeNo] = useState("");
  const [employeeDepartment, setEmployeeDepartment] = useState("");
  const [hiredOn, setHiredOn] = useState(localToday());
  const [bedRoomId, setBedRoomId] = useState("");
  const [bedCode, setBedCode] = useState("");
  const [requestEmployee, setRequestEmployee] = useState("");
  const [requestStart, setRequestStart] = useState(localToday());
  const [requestEnd, setRequestEnd] = useState("");
  const [requestReason, setRequestReason] = useState("企业员工住宿申请");
  const [selectedBeds, setSelectedBeds] = useState<Record<string, string>>({});
  const [operationReason, setOperationReason] = useState("经核实后办理");
  const [moveBed, setMoveBed] = useState("");
  const [moveDate, setMoveDate] = useState(() => { const d = new Date(); d.setDate(d.getDate() + 1); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); });
  const [checkoutDate, setCheckoutDate] = useState(localToday());
  const [offboardDate, setOffboardDate] = useState(localToday());
  const [offboardCandidate, setOffboardCandidate] = useState<Employee | null>(null);

  const companyOrganizations = useMemo(() => organizations.filter(x => x.org_type.toLowerCase() === "company"), [organizations]);
  const dormitoryOrganizations = useMemo(() => organizations.filter(x => x.org_type.toLowerCase() === "dormitory"), [organizations]);
  const dormitoryBuildings = useMemo(() => buildings.filter(x => x.organization_id === dormitoryId), [buildings, dormitoryId]);
  const dormitoryRooms = useMemo(() => rooms.filter(room => dormitoryBuildings.some(building => building.id === room.building_id)), [rooms, dormitoryBuildings]);
  const availableBeds = useMemo(() => beds.filter(x => x.status === "AVAILABLE" && !x.occupied), [beds]);

  const loadCore = useCallback(async () => {
    if (!token) return;
    const [orgs, bldgs, allRooms] = await Promise.all([
      apiRequest<Organization[]>("/organizations", token),
      apiRequest<Building[]>("/buildings", token),
      apiRequest<Room[]>("/rooms", token),
    ]);
    setOrganizations(orgs); setBuildings(bldgs); setRooms(allRooms);
    const companies = orgs.filter(x => x.org_type.toLowerCase() === "company");
    const dorms = orgs.filter(x => x.org_type.toLowerCase() === "dormitory");
    setCompanyId(current => current || companies[0]?.id || "");
    setDormitoryId(current => current || dorms[0]?.id || "");
  }, [token]);

  const loadDomain = useCallback(async () => {
    if (!token) return;
    const jobs: Promise<unknown>[] = [];
    if (companyId) {
      jobs.push(apiRequest<Department[]>(`/dormitory/departments?organization_id=${encodeURIComponent(companyId)}`, token).then(setDepartments));
      jobs.push(apiRequest<Employee[]>(`/dormitory/employees?organization_id=${encodeURIComponent(companyId)}`, token).then(setEmployees));
    } else { setDepartments([]); setEmployees([]); }
    if (dormitoryId) {
      jobs.push(apiRequest<Bed[]>(`/dormitory/beds?dormitory_organization_id=${encodeURIComponent(dormitoryId)}`, token).then(setBeds));
      jobs.push(apiRequest<StayRequest[]>(`/dormitory/stay-requests?dormitory_organization_id=${encodeURIComponent(dormitoryId)}`, token).then(setRequests));
      jobs.push(apiRequest<Assignment[]>(`/dormitory/assignments?dormitory_organization_id=${encodeURIComponent(dormitoryId)}`, token).then(setAssignments));
    } else { setBeds([]); setRequests([]); setAssignments([]); }
    await Promise.all(jobs);
  }, [token, companyId, dormitoryId]);

  useEffect(() => {
    setLoading(true); setError("");
    loadCore().catch(e => setError(messageOf(e))).finally(() => setLoading(false));
  }, [loadCore]);
  useEffect(() => {
    if (!companyId && !dormitoryId) return;
    loadDomain().catch(e => setError(messageOf(e)));
  }, [loadDomain, companyId, dormitoryId]);
  useEffect(() => {
    if (!dormitoryRooms.some(room => room.id === bedRoomId)) setBedRoomId(dormitoryRooms[0]?.id || "");
  }, [dormitoryRooms, bedRoomId]);
  useEffect(() => {
    if (!employees.some(employee => employee.id === requestEmployee)) setRequestEmployee(employees[0]?.id || "");
  }, [employees, requestEmployee]);

  async function perform(key: string, action: () => Promise<unknown>, success: string, reload = true): Promise<boolean> {
    setBusy(key); setError(""); setNotice("");
    try {
      await action();
      setNotice(success);
      if (reload) await loadDomain();
      return true;
    } catch (e) { setError(messageOf(e)); return false; }
    finally { setBusy(""); }
  }

  async function submitDepartment(event: FormEvent) {
    event.preventDefault();
    await perform("department", () => apiRequest("/dormitory/departments", token, {
      method: "POST", body: JSON.stringify({ organization_id: companyId, code: departmentCode || null, name: departmentName }),
    }), "部门已创建");
    setDepartmentName(""); setDepartmentCode("");
  }

  async function submitEmployee(event: FormEvent) {
    event.preventDefault();
    await perform("employee", () => apiRequest("/dormitory/employees/onboard", token, {
      method: "POST", body: JSON.stringify({ name: employeeName, phone: employeePhone || null, organization_id: companyId, department_id: employeeDepartment || null, employee_no: employeeNo, hired_on: hiredOn }),
    }), "员工档案已创建");
    setEmployeeName(""); setEmployeePhone(""); setEmployeeNo("");
  }

  async function createLink() {
    await perform("link", () => apiRequest("/dormitory/organization-links", token, {
      method: "POST", body: JSON.stringify({ company_organization_id: companyId, dormitory_organization_id: dormitoryId }),
    }), "企业与宿舍组织授权关系已建立", false);
  }

  async function submitBed(event: FormEvent) {
    event.preventDefault();
    await perform("bed", () => apiRequest("/dormitory/beds", token, {
      method: "POST", body: JSON.stringify({ room_id: bedRoomId, bed_code: bedCode }),
    }), "床位已创建");
    setBedCode("");
  }

  async function submitRequest(event: FormEvent) {
    event.preventDefault();
    await perform("request", () => apiRequest("/dormitory/stay-requests", token, {
      method: "POST", body: JSON.stringify({ employee_profile_id: requestEmployee, dormitory_organization_id: dormitoryId, requested_start_date: requestStart, expected_end_date: requestEnd || null, request_reason: requestReason }),
    }), "入住申请已提交");
  }

  async function approve(request: StayRequest) {
    const bedId = selectedBeds[request.id];
    if (!bedId) { setError("请先为申请选择一个可用床位"); return; }
    await perform(`approve-${request.id}`, () => apiRequest(`/dormitory/stay-requests/${request.id}/approve`, token, {
      method: "POST", body: JSON.stringify({ bed_id: bedId, reason: operationReason }),
    }), "入住申请已批准并分配床位");
  }

  async function reject(request: StayRequest) {
    await perform(`reject-${request.id}`, () => apiRequest(`/dormitory/stay-requests/${request.id}/reject`, token, {
      method: "POST", body: JSON.stringify({ reason: operationReason }),
    }), "入住申请已拒绝");
  }

  async function transfer(assignment: Assignment) {
    if (!moveBed) { setError("请先选择目标床位"); return; }
    await perform(`move-${assignment.id}`, () => apiRequest(`/dormitory/assignments/${assignment.id}/move`, token, {
      method: "POST", body: JSON.stringify({ new_bed_id: moveBed, effective_date: moveDate, reason: operationReason }),
    }), "调宿已完成");
  }

  async function checkout(assignment: Assignment) {
    await perform(`checkout-${assignment.id}`, () => apiRequest(`/dormitory/assignments/${assignment.id}/checkout`, token, {
      method: "POST", body: JSON.stringify({ end_date: checkoutDate, reason: operationReason }),
    }), "退宿已完成");
  }

  async function offboard(employee: Employee): Promise<boolean> {
    if (employee.employment_status === "LEFT") return false;
    return perform("offboard-" + employee.id, () => apiRequest("/dormitory/employees/" + employee.id + "/offboard", token, {
      method: "POST", body: JSON.stringify({ left_on: offboardDate, reason: operationReason }),
    }), "员工离职、住宿结束及门禁撤权已完成");
  }

  async function confirmOffboard() {
    if (offboardCandidate && await offboard(offboardCandidate)) setOffboardCandidate(null);
  }

  async function changeBedStatus(bed: Bed, status: string) {
    await perform(`bed-status-${bed.id}`, () => apiRequest(`/dormitory/beds/${bed.id}/status`, token, {
      method: "PATCH", body: JSON.stringify({ status }),
    }), "床位状态已更新");
  }

  if (session?.kind !== "tenant") return null;
  return <div className="page-stack dormitory-page">
    <div className="page-heading"><div><span className="eyebrow">EMPLOYEE HOUSING</span><h1>公司宿舍与员工住宿</h1><p>企业员工档案、宿舍床位、入住审批、调宿、退宿和离职联动。</p></div><button className="button button-secondary" onClick={() => void loadDomain()}><RefreshCw size={16}/>刷新数据</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert alert-success" role="status">{notice}</div>}
    {loading && <div className="loading">正在加载组织和宿舍数据…</div>}
    <div className="panel org-selectors">
      <label>企业组织<select value={companyId} onChange={e => setCompanyId(e.target.value)}><option value="">选择企业</option>{companyOrganizations.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>宿舍组织<select value={dormitoryId} onChange={e => setDormitoryId(e.target.value)}><option value="">选择宿舍组织</option>{dormitoryOrganizations.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <button className="button button-secondary" disabled={!companyId || !dormitoryId || !!busy} onClick={() => void createLink()}><Link2 size={16}/>建立企业宿舍授权</button>
    </div>
    <div className="dormitory-grid">
      <section className="panel"><div className="panel-heading"><div><h2><Building2 size={17}/>部门管理</h2><p>部门归属于所选企业组织</p></div></div>
        <form className="compact-form" onSubmit={submitDepartment}><input required placeholder="部门名称" value={departmentName} onChange={e => setDepartmentName(e.target.value)}/><input placeholder="部门编码" value={departmentCode} onChange={e => setDepartmentCode(e.target.value)}/><button className="button button-primary" disabled={!companyId || !!busy}>创建部门</button></form>
        <div className="simple-list">{departments.map(x => <div key={x.id}><strong>{x.name}</strong><small>{x.code || "无编码"}</small></div>)}{departments.length === 0 && <p className="muted">暂无部门</p>}</div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2><Users size={17}/>员工档案</h2><p>创建人员主体并关联企业员工编号</p></div><strong>{employees.length}</strong></div>
        <form className="compact-form" onSubmit={submitEmployee}><input required placeholder="员工姓名" value={employeeName} onChange={e => setEmployeeName(e.target.value)}/><input placeholder="联系电话" value={employeePhone} onChange={e => setEmployeePhone(e.target.value)}/><input required placeholder="员工编号" value={employeeNo} onChange={e => setEmployeeNo(e.target.value)}/><select value={employeeDepartment} onChange={e => setEmployeeDepartment(e.target.value)}><option value="">选择部门（可选）</option>{departments.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select><label className="inline-field">入职日期<input type="date" required value={hiredOn} onChange={e => setHiredOn(e.target.value)}/></label><button className="button button-primary" disabled={!companyId || !!busy}>创建员工档案</button></form>
        <div className="table-scroll"><table><thead><tr><th>员工</th><th>员工编号</th><th>部门</th><th>状态</th><th>离职</th></tr></thead><tbody>{employees.map(x => <tr key={x.id}><td>{x.name}<small className="table-sub">{x.phone || "无电话"}</small></td><td>{x.employee_no}</td><td>{x.department_name || "—"}</td><td>{x.employment_status}</td><td><button className="button button-danger button-small" disabled={x.employment_status === "LEFT" || !!busy} onClick={() => setOffboardCandidate(x)}>办理离职</button></td></tr>)}</tbody></table></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2><BedDouble size={17}/>床位资源</h2><p>按所选宿舍组织管理床位</p></div><strong>{beds.length}</strong></div>
        <form className="compact-form" onSubmit={submitBed}><select required value={bedRoomId} onChange={e => setBedRoomId(e.target.value)}><option value="">选择宿舍房间</option>{dormitoryRooms.map(room => { const building = dormitoryBuildings.find(x => x.id === room.building_id); return <option key={room.id} value={room.id}>{building?.name || "楼栋"} · {room.code}</option>; })}</select><input required placeholder="床位编号" value={bedCode} onChange={e => setBedCode(e.target.value)}/><button className="button button-primary" disabled={!dormitoryId || !!busy}>新增床位</button></form>
        <div className="table-scroll"><table><thead><tr><th>床位</th><th>房间</th><th>占用</th><th>状态</th><th>设置</th></tr></thead><tbody>{beds.map(x => <tr key={x.id}><td>{x.bed_code}</td><td>{x.building_name} · {x.room_code}</td><td>{x.occupied ? "已入住" : "空闲"}</td><td>{x.status}</td><td><select aria-label={`床位 ${x.bed_code} 状态`} value={x.status} disabled={!!busy} onChange={e => void changeBedStatus(x,e.target.value)}><option>AVAILABLE</option><option>MAINTENANCE</option><option>INACTIVE</option></select></td></tr>)}</tbody></table></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2><ClipboardCheck size={17}/>入住申请</h2><p>申请、审批并分配床位</p></div><strong>{requests.filter(x => x.status === "PENDING").length} 待审批</strong></div>
        <form className="compact-form" onSubmit={submitRequest}><select required value={requestEmployee} onChange={e => setRequestEmployee(e.target.value)}><option value="">选择员工</option>{employees.filter(x => x.employment_status === "ACTIVE").map(x => <option key={x.id} value={x.id}>{x.name} · {x.employee_no}</option>)}</select><label className="inline-field">入住日期<input type="date" required value={requestStart} onChange={e => setRequestStart(e.target.value)}/></label><label className="inline-field">预计退宿<input type="date" value={requestEnd} onChange={e => setRequestEnd(e.target.value)}/></label><input required value={requestReason} onChange={e => setRequestReason(e.target.value)} placeholder="申请原因"/><button className="button button-primary" disabled={!companyId || !dormitoryId || !!busy}>提交入住申请</button></form>
        <label className="inline-field reason-field">审批/调宿/退宿原因<input value={operationReason} onChange={e => setOperationReason(e.target.value)} minLength={3}/></label>
        <div className="table-scroll"><table><thead><tr><th>员工</th><th>日期</th><th>状态</th><th>分配床位</th><th>操作</th></tr></thead><tbody>{requests.map(x => { const employee = employees.find(e => e.id === x.employee_profile_id); return <tr key={x.id}><td>{employee?.name || x.employee_profile_id}</td><td>{x.requested_start_date}</td><td>{x.status}</td><td>{x.status === "PENDING" ? <select value={selectedBeds[x.id] || ""} onChange={e => setSelectedBeds(v => ({...v,[x.id]:e.target.value}))}><option value="">选择空床位</option>{availableBeds.map(b => <option key={b.id} value={b.id}>{b.building_name} · {b.room_code} · {b.bed_code}</option>)}</select> : "—"}</td><td>{x.status === "PENDING" ? <div className="button-row"><button className="button button-primary button-small" disabled={!!busy} onClick={() => void approve(x)}>批准</button><button className="button button-ghost button-small" disabled={!!busy} onClick={() => void reject(x)}>拒绝</button></div> : "—"}</td></tr>; })}</tbody></table></div>
      </section>
    </div>
    {offboardCandidate && <div className="confirm-panel"><h3>确认员工离职：{offboardCandidate.name}</h3><p>此操作会结束有效住宿、停用人员并撤销其有权限范围内的所有有效门禁凭证，同时写入审计记录。请确认日期和原因。</p><div className="assignment-tools"><label>离职日期<input type="date" value={offboardDate} onChange={e => setOffboardDate(e.target.value)}/></label><label>离职原因<input value={operationReason} onChange={e => setOperationReason(e.target.value)}/></label></div><div className="button-row"><button className="button button-ghost" onClick={() => setOffboardCandidate(null)}>取消</button><button className="button button-danger" disabled={!!busy || operationReason.trim().length < 3} onClick={() => void confirmOffboard()}>{busy ? "处理中…" : "确认离职并撤销权限"}</button></div></div>}
    <section className="panel"><div className="panel-heading"><div><h2>当前入住与历史分配</h2><p>调宿会保留原床位历史；退宿不会删除记录。</p></div><strong>{assignments.filter(x => x.status === "ACTIVE").length} 在住</strong></div>
      <div className="assignment-tools"><select value={moveBed} onChange={e => setMoveBed(e.target.value)}><option value="">调宿目标床位</option>{availableBeds.map(b => <option key={b.id} value={b.id}>{b.building_name} · {b.room_code} · {b.bed_code}</option>)}</select><label>调宿生效日<input type="date" value={moveDate} onChange={e => setMoveDate(e.target.value)}/></label><label>退宿日期<input type="date" value={checkoutDate} onChange={e => setCheckoutDate(e.target.value)}/></label><label>离职日期<input type="date" value={offboardDate} onChange={e => setOffboardDate(e.target.value)}/></label></div>
      <div className="table-scroll"><table><thead><tr><th>员工</th><th>床位</th><th>入住</th><th>预计退宿</th><th>实际退宿</th><th>状态</th><th>操作</th></tr></thead><tbody>{assignments.map(x => { const employee = employees.find(e => e.id === x.employee_profile_id); return <tr key={x.id}><td>{employee?.name || x.employee_profile_id}</td><td>{x.bed_code}</td><td>{x.start_date}</td><td>{x.expected_end_date || "—"}</td><td>{x.end_date || "—"}</td><td>{x.status}</td><td>{x.status === "ACTIVE" ? <div className="button-row"><button className="button button-secondary button-small" disabled={!!busy} onClick={() => void transfer(x)}>调宿</button><button className="button button-ghost button-small" disabled={!!busy} onClick={() => void checkout(x)}>退宿</button></div> : "—"}</td></tr>; })}</tbody></table></div>
    </section>
    <p className="muted">离职操作会结束员工住宿、停用人员并撤销其所有有权限范围内的有效门禁凭证。所有操作由后端重新校验组织权限并写入审计记录。</p>
  </div>;
}
