import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { MaintenanceWorkOrdersPage } from "./MaintenanceWorkOrdersPage";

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
function mockInitial(withMembers:boolean){
  api.mockResolvedValueOnce([{id:"org-1",name:"Central Property"}]);
  api.mockResolvedValueOnce([{id:"building-1",organization_id:"org-1",name:"Tower A"}]);
  api.mockResolvedValueOnce([{id:"room-1",building_id:"building-1",code:"A-101"}]);
  api.mockResolvedValueOnce([{id:"person-1",name:"Alice",organization_id:"org-1",is_active:true,person_type:"tenant"}]);
  api.mockResolvedValueOnce({items:[{id:"wo-1",organization_id:"org-1",room_id:"room-1",reporter_person_id:"person-1",title:"Water pipe leak",description:"Water is leaking under sink.",category:"PLUMBING",priority:"HIGH",status:"SUBMITTED",assigned_user_id:"user-2",created_by:"user-1",created_at:"2026-01-01T00:00:00Z"}],total:1});
  if(withMembers)api.mockResolvedValueOnce([{user_id:"user-2",username:"technician",role:"STAFF",is_active:true}]);
  api.mockResolvedValueOnce([{id:"event-1",work_order_id:"wo-1",actor_user_id:"user-1",event_type:"CREATED",new_status:"SUBMITTED",note:"工单已提交",created_at:"2026-01-01T00:00:00Z"}]);
}
describe("MaintenanceWorkOrdersPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});
  it("shows scoped work orders and their audit timeline",async()=>{
    mockInitial(true);
    render(<MaintenanceWorkOrdersPage/>);
    expect(await screen.findAllByText("Water pipe leak")).toBeTruthy();
    expect(await screen.findByText("工单已提交")).toBeTruthy();
    expect(screen.getByText("technician · STAFF")).toBeTruthy();
    expect(api.mock.calls.some(x=>x[0]==="/maintenance/work-orders?limit=100")).toBe(true);
  });
  it("keeps staff view read-only for creation and assignment forms",async()=>{
    setRole("STAFF");
    mockInitial(false);
    render(<MaintenanceWorkOrdersPage/>);
    expect(await screen.findAllByText("Water pipe leak")).toBeTruthy();
    expect(screen.queryByText("提交维修工单")).toBeNull();
    expect(screen.queryByText("分派成员")).toBeNull();
  });
});
