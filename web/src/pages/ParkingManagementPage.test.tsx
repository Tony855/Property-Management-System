import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { ParkingManagementPage } from "./ParkingManagementPage";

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
  api.mockResolvedValueOnce([{id:"person-1",name:"Alice",organization_id:"org-1",is_active:true}]);
  api.mockResolvedValueOnce([{id:"space-1",organization_id:"org-1",space_code:"P-001",hourly_rate_usd:2.5,status:"AVAILABLE"}]);
  api.mockResolvedValueOnce([{id:"vehicle-1",organization_id:"org-1",person_id:"person-1",plate_number:"KH-1234",vehicle_type:"CAR",is_active:true}]);
  api.mockResolvedValueOnce([{id:"permit-1",organization_id:"org-1",vehicle_id:"vehicle-1",space_id:"space-1",status:"ACTIVE"}]);
  api.mockResolvedValueOnce({items:[{id:"session-1",organization_id:"org-1",vehicle_id:"vehicle-1",space_id:"space-1",permit_id:"permit-1",entry_at:"2026-12-27T08:00:00Z",status:"IN_PARKING",fee_amount_usd:0}],total:1});
  api.mockResolvedValueOnce([{id:"event-1",session_id:"session-1",actor_user_id:"user-1",event_type:"ENTRY",note:"车辆已登记入场",created_at:"2026-12-27T08:00:00Z"}]);
}

describe("ParkingManagementPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});

  it("shows parking spaces, vehicles, permits and active sessions to managers",async()=>{
    mockInitial();
    render(<ParkingManagementPage/>);
    expect((await screen.findAllByText("KH-1234")).length).toBeGreaterThan(0);
    expect((await screen.findAllByText("P-001")).length).toBeGreaterThan(0);
    expect(await screen.findByText("车辆已登记入场")).toBeTruthy();
    expect(screen.getByText("停车位登记")).toBeTruthy();
    expect(screen.getByText("签发停车许可")).toBeTruthy();
    expect(api.mock.calls.some(x=>x[0]==="/parking/sessions?limit=100")).toBe(true);
  });

  it("allows staff to operate entry and exit but hides resource administration",async()=>{
    setRole("STAFF");
    mockInitial();
    render(<ParkingManagementPage/>);
    expect((await screen.findAllByText("KH-1234")).length).toBeGreaterThan(0);
    expect(screen.getByText("车辆入场登记")).toBeTruthy();
    expect(screen.queryByText("停车位登记")).toBeNull();
    expect(screen.queryByText("车辆登记")).toBeNull();
    expect(screen.queryByText("签发停车许可")).toBeNull();
  });
});
