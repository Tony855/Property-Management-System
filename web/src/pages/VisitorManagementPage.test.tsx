import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { VisitorManagementPage } from "./VisitorManagementPage";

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
function mockInitial(){
  api.mockResolvedValueOnce([{id:"org-1",name:"Central Property"}]);
  api.mockResolvedValueOnce([{id:"building-1",organization_id:"org-1",name:"Tower A"}]);
  api.mockResolvedValueOnce([{id:"room-1",building_id:"building-1",code:"A-101"}]);
  api.mockResolvedValueOnce([{id:"person-1",name:"Alice",organization_id:"org-1",is_active:true}]);
  api.mockResolvedValueOnce({items:[{id:"visitor-1",organization_id:"org-1",room_id:"room-1",host_person_id:"person-1",visitor_name:"Visitor Bob",visitor_phone:"+85512345678",purpose:"Family visit",expected_start_at:"2026-12-27T08:00:00Z",expected_end_at:"2026-12-27T10:00:00Z",status:"PENDING",created_by:"user-1",created_at:"2026-12-27T07:00:00Z"}],total:1});
  api.mockResolvedValueOnce([{id:"event-1",visitor_pass_id:"visitor-1",actor_user_id:"user-1",event_type:"CREATED",note:"访客预约已提交",created_at:"2026-12-27T07:00:00Z"}]);
}

describe("VisitorManagementPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});

  it("shows visitor reservations, approval controls and immutable event history",async()=>{
    mockInitial();
    render(<VisitorManagementPage/>);
    expect(await screen.findByText("Visitor Bob")).toBeTruthy();
    expect(await screen.findByText("访客预约已提交")).toBeTruthy();
    expect(screen.getByRole("button",{name:"批准"})).toBeTruthy();
    expect(api.mock.calls.some(x=>x[0]==="/visitors?limit=100")).toBe(true);
    expect(api.mock.calls.some(x=>x[0]==="/buildings")).toBe(true);
  });

  it("allows staff to register and process visits but hides approval controls",async()=>{
    setRole("STAFF");
    mockInitial();
    render(<VisitorManagementPage/>);
    expect(await screen.findByText("Visitor Bob")).toBeTruthy();
    expect(screen.getByText("登记访客预约")).toBeTruthy();
    expect(screen.queryByRole("button",{name:"批准"})).toBeNull();
    expect(screen.queryByRole("button",{name:"拒绝"})).toBeNull();
  });
});
