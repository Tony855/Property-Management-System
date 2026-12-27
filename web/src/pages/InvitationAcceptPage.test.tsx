import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { InvitationAcceptPage } from "./InvitationAcceptPage";

vi.mock("../auth/AuthContext",()=>({useAuth:vi.fn()}));
vi.mock("../lib/api",()=>({apiRequest:vi.fn()}));
const api=vi.mocked(apiRequest);
const auth=vi.mocked(useAuth);
describe("InvitationAcceptPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{
    api.mockReset();
    auth.mockReturnValue({
      session:{kind:"platform",token:"platform-token",expiresIn:1800,expiresAt:Date.now()+1800000},
      loginPlatform:vi.fn(),loginTenant:vi.fn(),logout:vi.fn(),
    });
  });
  it("accepts an invitation using a platform identity token",async()=>{
    api.mockResolvedValueOnce({user_id:"user-1",username:"existing.user",tenant_id:"tenant-1",tenant_slug:"central-property",role:"STAFF",is_active:true,invitation_status:"ACCEPTED"});
    render(<MemoryRouter initialEntries={["/invitation/accept?id=invite-1"]}><InvitationAcceptPage/></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("邀请令牌"),{target:{value:"one-time-invitation-token-0123456789"}});
    fireEvent.click(screen.getByRole("button",{name:"验证并加入租户"}));
    expect(await screen.findByText("central-property")).toBeTruthy();
    expect(api).toHaveBeenCalledWith("/tenant/members/invitations/invite-1/accept","platform-token",expect.objectContaining({method:"POST"}));
  });
});
