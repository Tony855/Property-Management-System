import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { TenantMembersPage } from "./TenantMembersPage";

vi.mock("../auth/AuthContext",()=>({useAuth:vi.fn()}));
vi.mock("../lib/api",()=>({apiRequest:vi.fn()}));
const api=vi.mocked(apiRequest);
const auth=vi.mocked(useAuth);
function setRole(role:string){
  auth.mockReturnValue({
    session:{kind:"tenant",token:"tenant-token",expiresIn:1800,expiresAt:Date.now()+1800000,role,tenantId:"tenant-1",tenantSlug:"tenant"},
    loginPlatform:vi.fn(),loginTenant:vi.fn(),logout:vi.fn(),
  });
}
describe("TenantMembersPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});
  it("creates an invitation and displays its one-time token",async()=>{
    api.mockResolvedValueOnce([{user_id:"user-1",username:"existing.user",role:"STAFF",is_active:true,created_at:"2026-01-01T00:00:00Z"}]);
    api.mockResolvedValueOnce([]);
    api.mockResolvedValueOnce({id:"invite-1",username:"existing.user",role:"VIEWER",status:"PENDING",expires_at:"2026-01-04T00:00:00Z",created_at:"2026-01-01T00:00:00Z",invitation_token:"one-time-invitation-token-0123456789"});
    api.mockResolvedValueOnce([{user_id:"user-1",username:"existing.user",role:"STAFF",is_active:true,created_at:"2026-01-01T00:00:00Z"}]);
    api.mockResolvedValueOnce([{id:"invite-1",username:"existing.user",role:"VIEWER",status:"PENDING",expires_at:"2026-01-04T00:00:00Z",created_at:"2026-01-01T00:00:00Z"}]);
    render(<MemoryRouter><TenantMembersPage/></MemoryRouter>);
    expect(await screen.findByText("existing.user")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("现有平台用户名"),{target:{value:"existing.user"}});
    fireEvent.click(screen.getByRole("button",{name:"创建安全邀请"}));
    expect(await screen.findByText("one-time-invitation-token-0123456789")).toBeTruthy();
    expect(api.mock.calls.some(x=>x[0]==="/tenant/members/invitations"&&x[2]?.method==="POST")).toBe(true);
  });
  it("does not expose member management to staff",()=>{
    setRole("STAFF");
    render(<TenantMembersPage/>);
    expect(screen.getByText("当前账号没有成员管理权限。")).toBeTruthy();
    expect(api).not.toHaveBeenCalled();
  });
});
