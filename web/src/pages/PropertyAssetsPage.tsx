import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Building2, Home, Plus, RefreshCw, Warehouse } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization = { id: string; name: string; org_type: string; address?: string | null; contact_name?: string | null; contact_phone?: string | null; price_per_person: number };
type Building = { id: string; organization_id: string; name: string; code?: string | null };
type Room = { id: string; building_id: string; code: string; floor?: number | null; area_sqm?: number | null; monthly_rent: number; status: string };

function errorMessage(error: unknown) { return error instanceof Error ? error.message : "操作失败，请检查服务状态"; }
const orgLabels: Record<string,string> = { property: "物业项目", company: "企业", dormitory: "宿舍", rental: "出租物业" };
const roomLabels: Record<string,string> = { vacant: "空置", occupied: "已占用", maintenance: "维修中" };

export function PropertyAssetsPage() {
  const { session } = useAuth();
  const token = session?.kind === "tenant" ? session.token : "";
  const canManage = session?.kind === "tenant" && ["TENANT_OWNER", "TENANT_ADMIN"].includes(session.role);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [buildings, setBuildings] = useState<Building[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [selectedOrganization, setSelectedOrganization] = useState("");
  const [selectedBuilding, setSelectedBuilding] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [orgName, setOrgName] = useState("");
  const [orgType, setOrgType] = useState("property");
  const [orgAddress, setOrgAddress] = useState("");
  const [orgContact, setOrgContact] = useState("");
  const [orgPhone, setOrgPhone] = useState("");
  const [buildingName, setBuildingName] = useState("");
  const [buildingCode, setBuildingCode] = useState("");
  const [roomCode, setRoomCode] = useState("");
  const [roomFloor, setRoomFloor] = useState("");
  const [roomArea, setRoomArea] = useState("");
  const [roomRent, setRoomRent] = useState("0");

  const visibleBuildings = useMemo(() => buildings.filter(x => x.organization_id === selectedOrganization), [buildings, selectedOrganization]);
  const visibleRooms = useMemo(() => rooms.filter(x => visibleBuildings.some(b => b.id === x.building_id) && (!selectedBuilding || x.building_id === selectedBuilding)), [rooms, visibleBuildings, selectedBuilding]);
  const buildingNameById = useMemo(() => Object.fromEntries(buildings.map(x => [x.id, x.name])), [buildings]);

  const loadAssets = useCallback(async () => {
    if (!token) { setOrganizations([]); setBuildings([]); setRooms([]); return; }
    const [orgs, bldgs, units] = await Promise.all([
      apiRequest<Organization[]>("/organizations", token),
      apiRequest<Building[]>("/buildings", token),
      apiRequest<Room[]>("/rooms", token),
    ]);
    setOrganizations(orgs); setBuildings(bldgs); setRooms(units);
    setSelectedOrganization(current => orgs.some(x => x.id === current) ? current : orgs[0]?.id || "");
    setSelectedBuilding(current => bldgs.some(x => x.id === current) ? current : "");
  }, [token]);

  useEffect(() => {
    let active = true;
    loadAssets().catch(e => { if (active) setError(errorMessage(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [loadAssets]);

  async function submit(label: string, request: () => Promise<unknown>, reset: () => void) {
    setBusy(label); setError(""); setNotice("");
    try {
      await request();
      reset();
      await loadAssets();
      setNotice("资料已保存。");
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(""); }
  }

  function createOrganization(event: FormEvent) {
    event.preventDefault();
    void submit("organization", () => apiRequest("/organizations", token, {
      method: "POST",
      body: JSON.stringify({
        name: orgName.trim(), org_type: orgType, address: orgAddress.trim() || null,
        contact_name: orgContact.trim() || null, contact_phone: orgPhone.trim() || null,
        price_per_person: 0,
      }),
    }), () => { setOrgName(""); setOrgAddress(""); setOrgContact(""); setOrgPhone(""); });
  }

  function createBuilding(event: FormEvent) {
    event.preventDefault();
    if (!selectedOrganization) return;
    void submit("building", () => apiRequest("/buildings", token, {
      method: "POST", body: JSON.stringify({
        organization_id: selectedOrganization, name: buildingName.trim(), code: buildingCode.trim() || null,
      }),
    }), () => { setBuildingName(""); setBuildingCode(""); });
  }

  function createRoom(event: FormEvent) {
    event.preventDefault();
    if (!selectedBuilding) return;
    const floor = roomFloor.trim() ? Number(roomFloor) : null;
    const area = roomArea.trim() ? Number(roomArea) : null;
    const rent = Number(roomRent);
    if ((floor !== null && !Number.isInteger(floor)) || (area !== null && (!Number.isFinite(area) || area <= 0)) || !Number.isFinite(rent) || rent < 0) {
      setError("楼层必须为整数，面积必须大于 0，月租不能小于 0。"); return;
    }
    void submit("room", () => apiRequest("/rooms", token, {
      method: "POST", body: JSON.stringify({
        building_id: selectedBuilding, code: roomCode.trim(), floor, area_sqm: area,
        monthly_rent: rent, status: "vacant",
      }),
    }), () => { setRoomCode(""); setRoomFloor(""); setRoomArea(""); setRoomRent("0"); });
  }

  return <div className="page-stack property-assets-page">
    <div className="page-heading"><div><span className="eyebrow">PROPERTY ASSETS</span><h1>物业资产管理</h1><p>统一维护组织、物业项目、楼栋和房间基础档案。</p></div><button className="button button-ghost" disabled={!!busy || loading} onClick={() => { setLoading(true); loadAssets().catch(e => setError(errorMessage(e))).finally(() => setLoading(false)); }}><RefreshCw size={15}/>刷新</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert alert-success" role="status">{notice}</div>}
    <div className="stat-grid">
      <div className="stat-card"><Building2 size={18}/><span>组织</span><strong>{organizations.length}</strong></div>
      <div className="stat-card"><Warehouse size={18}/><span>楼栋</span><strong>{buildings.length}</strong></div>
      <div className="stat-card"><Home size={18}/><span>房间/单元</span><strong>{rooms.length}</strong></div>
    </div>
    {canManage && <div className="property-forms-grid">
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>新增组织</h2></div><form className="property-form" onSubmit={createOrganization}>
        <label>组织名称<input value={orgName} onChange={e => setOrgName(e.target.value)} required maxLength={200} placeholder="例如：中央花园物业"/></label>
        <label>组织类型<select value={orgType} onChange={e => setOrgType(e.target.value)}><option value="property">物业项目</option><option value="company">企业</option><option value="dormitory">宿舍</option><option value="rental">出租物业</option></select></label>
        <label>地址<input value={orgAddress} onChange={e => setOrgAddress(e.target.value)} maxLength={300}/></label>
        <div className="property-inline-fields"><label>联系人<input value={orgContact} onChange={e => setOrgContact(e.target.value)} maxLength={100}/></label><label>联系电话<input value={orgPhone} onChange={e => setOrgPhone(e.target.value)} maxLength={50}/></label></div>
        <button className="button button-primary" type="submit" disabled={!!busy || !orgName.trim()}>{busy === "organization" ? "保存中…" : "创建组织"}</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>新增楼栋</h2></div><form className="property-form" onSubmit={createBuilding}>
        <label>所属组织<select value={selectedOrganization} onChange={e => { setSelectedOrganization(e.target.value); setSelectedBuilding(""); }} required><option value="">请选择组织</option>{organizations.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label>楼栋名称<input value={buildingName} onChange={e => setBuildingName(e.target.value)} required maxLength={200} placeholder="例如：A 栋"/></label>
        <label>楼栋编号<input value={buildingCode} onChange={e => setBuildingCode(e.target.value)} maxLength={50} placeholder="可选"/></label>
        <button className="button button-primary" type="submit" disabled={!!busy || !selectedOrganization || !buildingName.trim()}>{busy === "building" ? "保存中…" : "创建楼栋"}</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Plus size={18}/>新增房间/单元</h2></div><form className="property-form" onSubmit={createRoom}>
        <label>所属楼栋<select value={selectedBuilding} onChange={e => setSelectedBuilding(e.target.value)} required><option value="">请选择楼栋</option>{visibleBuildings.map(x => <option key={x.id} value={x.id}>{x.name}{x.code ? `（${x.code}）` : ""}</option>)}</select></label>
        <label>房号<input value={roomCode} onChange={e => setRoomCode(e.target.value)} required maxLength={50} placeholder="例如：1201"/></label>
        <div className="property-inline-fields"><label>楼层<input type="number" value={roomFloor} onChange={e => setRoomFloor(e.target.value)} step="1"/></label><label>面积（㎡）<input type="number" value={roomArea} onChange={e => setRoomArea(e.target.value)} min="0" step="0.01"/></label></div>
        <label>月租（USD）<input type="number" value={roomRent} onChange={e => setRoomRent(e.target.value)} min="0" step="0.01" required/></label>
        <button className="button button-primary" type="submit" disabled={!!busy || !selectedBuilding || !roomCode.trim()}>{busy === "room" ? "保存中…" : "创建房间"}</button>
      </form></section>
    </div>}
    <section className="panel"><div className="panel-heading"><h2><Building2 size={18}/>组织与资产清单</h2><span className="muted">按组织查看楼栋和房间</span></div>
      <div className="property-filters"><label>组织<select value={selectedOrganization} onChange={e => { setSelectedOrganization(e.target.value); setSelectedBuilding(""); }}><option value="">全部组织</option>{organizations.map(x => <option key={x.id} value={x.id}>{x.name} · {orgLabels[x.org_type.toLowerCase()] || x.org_type}</option>)}</select></label><label>楼栋<select value={selectedBuilding} onChange={e => setSelectedBuilding(e.target.value)}><option value="">全部楼栋</option>{visibleBuildings.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label></div>
      {loading ? <div className="loading">正在加载物业资产…</div> : <div className="table-scroll"><table className="property-assets-table"><thead><tr><th>组织</th><th>楼栋</th><th>房号</th><th>楼层</th><th>面积</th><th>月租</th><th>状态</th></tr></thead><tbody>{visibleRooms.map(room => {
        const building = buildings.find(x => x.id === room.building_id);
        const org = organizations.find(x => x.id === building?.organization_id);
        return <tr key={room.id}><td>{org?.name || "—"}<small>{orgLabels[org?.org_type.toLowerCase() || ""] || org?.org_type}</small></td><td>{buildingNameById[room.building_id] || "—"}</td><td><strong>{room.code}</strong></td><td>{room.floor ?? "—"}</td><td>{room.area_sqm ? `${room.area_sqm} ㎡` : "—"}</td><td>{Number(room.monthly_rent || 0).toFixed(2)}</td><td>{roomLabels[room.status.toLowerCase()] || room.status}</td></tr>;
      })}{visibleRooms.length === 0 && <tr><td colSpan={7} className="empty-cell">暂无房间/单元记录。</td></tr>}</tbody></table></div>}
    </section>
    {!canManage && <div className="notice">当前账号仅可查看其授权组织范围内的物业资产；创建操作需要租户所有者或管理员权限。</div>}
  </div>;
}
