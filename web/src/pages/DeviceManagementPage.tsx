import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Activity, Copy, KeyRound, Plus, RefreshCw, ShieldAlert, ShieldCheck, Unplug } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Device = {
  id: string; device_uid: string; device_type: string; name: string; status: "ACTIVE" | "INACTIVE" | "UNBOUND";
  is_online: boolean; last_seen_at?: string | null; firmware_version?: string | null;
  heartbeat_count: number; has_device_key: boolean; api_key_version: number;
  key_rotated_at?: string | null; key_revoked_at?: string | null; created_at: string;
};
type DeviceResult = Device & { device_api_key?: string };

function errorMessage(error: unknown) { return error instanceof Error ? error.message : "操作失败，请检查服务状态"; }
function timeLabel(value?: string | null) {
  if (!value) return "尚未收到心跳";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "时间未知" : date.toLocaleString();
}

export function DeviceManagementPage() {
  const { session } = useAuth();
  const token = session?.kind === "tenant" ? session.token : "";
  const canManage = session?.kind === "tenant" && ["TENANT_OWNER", "TENANT_ADMIN"].includes(session.role);
  const [devices, setDevices] = useState<Device[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [deviceUid, setDeviceUid] = useState("");
  const [deviceType, setDeviceType] = useState("SENSOR");
  const [deviceName, setDeviceName] = useState("");
  const [issuedKey, setIssuedKey] = useState("");
  const [issuedFor, setIssuedFor] = useState("");

  const loadDevices = useCallback(async () => {
    if (!token || !canManage) { setDevices([]); setLoading(false); return; }
    const result = await apiRequest<Device[]>("/tenant/devices", token);
    setDevices(result);
    setLoading(false);
  }, [token, canManage]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    loadDevices().catch(e => { if (active) setError(errorMessage(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [loadDevices]);

  async function register(event: FormEvent) {
    event.preventDefault();
    if (!deviceUid.trim() || !deviceName.trim()) return;
    setBusy("register"); setError(""); setNotice(""); setIssuedKey("");
    try {
      const result = await apiRequest<DeviceResult>("/tenant/devices", token, {
        method: "POST", body: JSON.stringify({ device_uid: deviceUid.trim(), device_type: deviceType, name: deviceName.trim() }),
      });
      setIssuedKey(result.device_api_key || "");
      setIssuedFor(result.device_uid);
      setDeviceUid(""); setDeviceName("");
      setNotice("设备注册成功。请立即安全保存本次显示的设备密钥；关闭页面后无法再次查看。");
      await loadDevices();
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(""); }
  }

  async function action(device: Device, operation: "activate" | "deactivate" | "unbind" | "rotate-key" | "revoke-key") {
    const labels = { activate: "重新启用", deactivate: "停用", unbind: "永久解绑", "rotate-key": "轮换密钥", "revoke-key": "撤销密钥" };
    if (operation === "unbind" && !window.confirm(`确认永久解绑设备「${device.name}」？该操作不可恢复。`)) return;
    if (operation === "revoke-key" && !window.confirm(`确认撤销设备「${device.name}」的密钥？设备将无法继续发送心跳。`)) return;
    setBusy(device.id); setError(""); setNotice(""); setIssuedKey("");
    try {
      const result = await apiRequest<DeviceResult>(`/tenant/devices/${device.id}/${operation}`, token, { method: "POST" });
      if (result.device_api_key) {
        setIssuedKey(result.device_api_key);
        setIssuedFor(device.device_uid);
        setNotice("密钥已轮换。旧密钥立即失效，请安全保存新密钥；关闭页面后无法再次查看。");
      } else setNotice(`设备已完成：${labels[operation]}。`);
      await loadDevices();
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(""); }
  }

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(issuedKey);
      setNotice("设备密钥已复制。请将其保存在设备安全存储中。");
    } catch { setError("当前浏览器不允许自动复制，请手动选择并复制密钥。"); }
  }

  if (!canManage) return <div className="page-stack"><div className="page-heading"><div><span className="eyebrow">DEVICE MANAGEMENT</span><h1>设备管理</h1><p>只有租户所有者和租户管理员可以管理设备。</p></div></div><div className="alert alert-error">当前账号没有设备管理权限。</div></div>;

  return <div className="page-stack device-management-page">
    <div className="page-heading"><div><span className="eyebrow">DEVICE MANAGEMENT</span><h1>设备管理</h1><p>登记设备、管理设备密钥，并查看最近心跳和在线状态。</p></div><button className="button button-ghost" disabled={!!busy || loading} onClick={() => { setLoading(true); loadDevices().catch(e => setError(errorMessage(e))).finally(() => setLoading(false)); }}><RefreshCw size={15}/>刷新</button></div>
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert alert-success" role="status">{notice}</div>}
    {issuedKey && <section className="panel issued-key-panel"><div className="issued-key-heading"><KeyRound size={18}/><strong>设备密钥（仅本次可见）</strong></div><p>设备标识：{issuedFor}。请立即复制并写入设备安全存储，不要发送到群聊或普通日志。</p><code>{issuedKey}</code><button className="button button-primary button-small" onClick={() => void copyKey()}><Copy size={14}/>复制密钥</button></section>}
    <section className="panel">
      <div className="panel-heading"><h2><Plus size={18}/>登记新设备</h2><span className="muted">密钥只返回一次</span></div>
      <form className="device-register-form" onSubmit={register}>
        <label>设备唯一标识<input value={deviceUid} onChange={e => setDeviceUid(e.target.value)} minLength={3} maxLength={128} required placeholder="例如：WATER-METER-001"/></label>
        <label>设备类型<select value={deviceType} onChange={e => setDeviceType(e.target.value)}><option value="SENSOR">传感器</option><option value="WATER_METER">水表</option><option value="ELECTRICITY_METER">电表</option><option value="ACCESS_CONTROLLER">门禁控制器</option><option value="GATEWAY">网关</option><option value="OTHER">其他</option></select></label>
        <label>设备名称<input value={deviceName} onChange={e => setDeviceName(e.target.value)} maxLength={120} required placeholder="输入设备名称"/></label>
        <button className="button button-primary" type="submit" disabled={!!busy || !deviceUid.trim() || !deviceName.trim()}>{busy === "register" ? "正在登记…" : "登记设备并签发密钥"}</button>
      </form>
    </section>
    <section className="panel">
      <div className="panel-heading"><h2><Activity size={18}/>设备清单</h2><span className="muted">{devices.length} 台设备</span></div>
      {loading ? <div className="loading">正在加载设备…</div> : devices.length === 0 ? <div className="empty-state">暂无设备，请先登记设备。</div> : <div className="table-scroll"><table className="device-table"><thead><tr><th>设备</th><th>状态</th><th>最近心跳</th><th>固件/心跳数</th><th>密钥</th><th>操作</th></tr></thead><tbody>{devices.map(device => <tr key={device.id}>
        <td><strong>{device.name}</strong><small>{device.device_uid} · {device.device_type}</small></td>
        <td><span className={`device-status ${device.status.toLowerCase()}`}>{device.status === "ACTIVE" ? (device.is_online ? "在线" : "离线") : device.status === "INACTIVE" ? "已停用" : "已解绑"}</span></td>
        <td>{timeLabel(device.last_seen_at)}</td>
        <td>{device.firmware_version || "未知"}<small>心跳 {device.heartbeat_count || 0} 次</small></td>
        <td><span>{device.has_device_key ? `有效 · v${device.api_key_version}` : "已撤销/未签发"}</span>{device.key_revoked_at && <small>撤销于 {timeLabel(device.key_revoked_at)}</small>}</td>
        <td><div className="device-actions">
          {device.status === "ACTIVE" ? <button className="button button-ghost button-small" disabled={!!busy} onClick={() => void action(device,"deactivate")}>停用</button> : device.status === "INACTIVE" ? <button className="button button-ghost button-small" disabled={!!busy} onClick={() => void action(device,"activate")}>启用</button> : null}
          {device.status !== "UNBOUND" && <><button className="button button-ghost button-small" disabled={!!busy} onClick={() => void action(device,"rotate-key")}>轮换密钥</button>{device.has_device_key && <button className="button button-ghost button-small" disabled={!!busy} onClick={() => void action(device,"revoke-key")}>撤销密钥</button>}<button className="button button-danger button-small" disabled={!!busy} onClick={() => void action(device,"unbind")}>解绑</button></>}
        </div></td>
      </tr>)}</tbody></table></div>}
    </section>
    <div className="notice"><ShieldCheck size={17}/>设备密钥不会在设备清单中显示。心跳接口只更新设备在线与固件信息，不会直接生成物业账单或收款。</div>
  </div>;
}
