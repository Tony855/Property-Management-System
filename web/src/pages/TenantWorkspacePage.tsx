import { ArrowRight, ClipboardList, Cpu, DoorOpen, Home, Users, UserPlus, Wallet, Wifi, Wrench, UserRound, CarFront } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export function TenantWorkspacePage() {
  const { session } = useAuth();
  if (session?.kind !== "tenant") return null;
  return <div className="page-stack">
    <div className="page-heading"><div><span className="eyebrow">TENANT WORKSPACE</span><h1>租户工作区</h1><p>当前企业：{session.tenantSlug} · 当前角色：{session.role}</p></div></div>
    <div className="content-grid">
      <article className="panel workspace-card"><Home size={22}/><h2>物业资产</h2><p>组织、物业项目、楼栋和房间/单元档案。</p><Link to="/tenant/property-assets" className="table-link">管理物业资产 <span>→</span></Link></article>
      <article className="panel workspace-card"><Users size={22}/><h2>组织与人员</h2><p>企业、部门、员工、业主和住户。</p><span className="muted">按租户和组织范围授权。</span><Link to="/tenant/people-contracts" className="table-link">管理住户与租赁合同 <span>→</span></Link><Link to="/tenant/dormitory" className="table-link">管理员工住宿 <span>→</span></Link><Link to="/tenant/finance-reconciliation" className="table-link">银行流水对账 <span>→</span></Link></article>
      <article className="panel workspace-card"><Wrench size={22}/><h2>维修工单</h2><p>报修、分派、维修进度和审计时间线。</p><Link to="/tenant/maintenance" className="table-link">管理维修工单 <span>→</span></Link></article>
      <article className="panel workspace-card"><CarFront size={22}/><h2>停车管理</h2><p>车辆档案、停车位、许可、进出场和停车费用。</p><Link to="/tenant/parking" className="table-link">管理停车 <span>→</span></Link></article>
      <article className="panel workspace-card"><UserRound size={22}/><h2>访客管理</h2><p>访客预约、审批、登记入场和离场记录。</p><Link to="/tenant/visitors" className="table-link">管理访客 <span>→</span></Link></article>
      <article className="panel workspace-card"><UserPlus size={22}/><h2>成员与邀请</h2><p>租户成员角色、新账号和已验证邀请。</p><Link to="/tenant/members" className="table-link">管理成员 <span>→</span></Link></article>
      <article className="panel workspace-card"><DoorOpen size={22}/><h2>门禁管理</h2><p>门禁凭证签发/撤销和通行日志。</p><Link to="/tenant/access-control" className="table-link">管理门禁凭证 <span>→</span></Link></article>
      <article className="panel workspace-card"><Wallet size={22}/><h2>财务收款</h2><p>账单收款、支付冲正、审计调整和人数计费。</p><Link to="/tenant/finance-operations" className="table-link">进入财务管理 <span>→</span></Link></article>
      <article className="panel workspace-card"><Wifi size={22}/><h2>水电与宽带</h2><p>水电读数计费、宽带套餐、订阅和预付续费。</p><Link to="/tenant/utilities-broadband" className="table-link">管理水电与宽带 <span>→</span></Link></article>
      <article className="panel workspace-card"><Cpu size={22}/><h2>设备管理</h2><p>设备登记、密钥轮换/撤销、心跳和在线状态。</p><Link to="/tenant/devices" className="table-link">管理设备 <span>→</span></Link></article>
      <article className="panel workspace-card"><ClipboardList size={22}/><h2>运营业务</h2><p>账单、收款、水电、宽带、维修和门禁。</p><span className="muted">业务流程逐批开放。</span></article>
    </div>
    <div className="notice"><ArrowRight size={17}/>当前版本先提供安全登录和工作区框架，不将尚未交付的业务页面显示为已完成。</div>
  </div>;
}
