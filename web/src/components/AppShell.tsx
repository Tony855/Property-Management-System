import { Banknote, BedDouble, Building2, Cpu, Home, LayoutDashboard, LogOut, ShieldCheck, Users, Wifi, Wallet, DoorOpen, UserPlus, Wrench, UserRound, CarFront } from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export function AppShell({ kind }: { kind: "platform" | "tenant" }) {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const isPlatform = kind === "platform";
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark">E</span><span>EPMS<small>管理平台</small></span></div>
      <div className="nav-caption">{isPlatform ? "平台控制平面" : "租户业务工作区"}</div>
      <nav>{isPlatform ? <>
        <NavLink to="/platform"><LayoutDashboard size={17}/>平台总览</NavLink>
        <NavLink to="/platform/tenants"><Building2 size={17}/>租户管理</NavLink>
      </> : <><NavLink to="/tenant"><Building2 size={17}/>工作区首页</NavLink><NavLink to="/tenant/dormitory"><BedDouble size={17}/>公司宿舍</NavLink><NavLink to="/tenant/finance-reconciliation"><Banknote size={17}/>银行对账</NavLink><NavLink to="/tenant/devices"><Cpu size={17}/>设备管理</NavLink><NavLink to="/tenant/property-assets"><Home size={17}/>物业资产</NavLink><NavLink to="/tenant/people-contracts"><Users size={17}/>人员与合同</NavLink><NavLink to="/tenant/utilities-broadband"><Wifi size={17}/>水电与宽带</NavLink><NavLink to="/tenant/finance-operations"><Wallet size={17}/>财务收款</NavLink><NavLink to="/tenant/access-control"><DoorOpen size={17}/>门禁管理</NavLink><NavLink to="/tenant/members"><UserPlus size={17}/>成员管理</NavLink><NavLink to="/tenant/maintenance"><Wrench size={17}/>维修工单</NavLink><NavLink to="/tenant/visitors"><UserRound size={17}/>访客管理</NavLink><NavLink to="/tenant/parking"><CarFront size={17}/>停车管理</NavLink></>}</nav>
      <div className="sidebar-bottom"><ShieldCheck size={16}/>身份与租户隔离</div>
    </aside>
    <main className="main-area">
      <header className="topbar">
        <div><span className="eyebrow">{isPlatform ? "PLATFORM ADMINISTRATION" : "TENANT WORKSPACE"}</span><strong>{isPlatform ? "平台管理" : (session?.kind === "tenant" ? session.tenantSlug : "租户工作区")}</strong></div>
        <div className="user-area"><span>{session?.kind === "tenant" ? session.role : "平台身份"}</span><button className="button button-ghost" onClick={() => { logout(); navigate("/login"); }}><LogOut size={16}/>退出</button></div>
      </header>
      <section className="page-content"><Outlet/></section>
    </main>
  </div>;
}
