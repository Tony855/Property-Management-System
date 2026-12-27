import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { UtilitiesBroadbandPage } from "./UtilitiesBroadbandPage";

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
function mockData(){
  api.mockResolvedValueOnce([{id:"org-1",name:"Central Property"}]);
  api.mockResolvedValueOnce([{id:"building-1",organization_id:"org-1",name:"Tower A"}]);
  api.mockResolvedValueOnce([{id:"room-1",building_id:"building-1",code:"A-101",status:"vacant"}]);
  api.mockResolvedValueOnce([{id:"meter-1",room_id:"room-1",meter_type:"water",meter_no:"W-001",unit_price:0.5,last_reading:100}]);
  api.mockResolvedValueOnce([{id:"reading-1",meter_id:"meter-1",reading_date:"2026-01-01",reading_value:125,consumption:25,amount:12.5,invoice_id:"invoice-water-001"}]);
  api.mockResolvedValueOnce([{id:"plan-1",name:"Fiber 100M",bandwidth_mbps:100,monthly_price:12}]);
  api.mockResolvedValueOnce([{id:"sub-1",room_id:"room-1",plan_id:"plan-1",start_date:"2026-01-01",paid_until:"2026-02-01",is_active:true}]);
  api.mockResolvedValueOnce([{id:"invoice-broadband-1",invoice_type:"broadband",room_id:"room-1",period:"2026-01",amount_usd:12,paid_amount_usd:0,status:"pending"}]);
}

describe("UtilitiesBroadbandPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});

  it("loads utility readings, broadband subscriptions and linked invoices",async()=>{
    mockData();
    render(<UtilitiesBroadbandPage/>);
    expect((await screen.findAllByText("A-101")).length).toBeGreaterThan(0);
    expect(screen.getByText("12.50")).toBeTruthy();
    expect(screen.getByText("Fiber 100M")).toBeTruthy();
    expect(screen.getByText("invoice-broadban")).toBeTruthy();
    expect(api.mock.calls.map(x=>x[0])).toEqual([
      "/organizations","/buildings","/rooms","/utilities/meters","/utilities/readings",
      "/broadband/plans","/broadband/subscriptions","/invoices",
    ]);
  });

  it("allows staff to view scoped utility data but hides write forms",async()=>{
    setRole("STAFF");
    mockData();
    render(<UtilitiesBroadbandPage/>);
    expect((await screen.findAllByText("A-101")).length).toBeGreaterThan(0);
    expect(screen.queryByText("登记水电表")).toBeNull();
    expect(screen.queryByText("创建宽带套餐")).toBeNull();
    expect(screen.queryByText("提交水电读数")).toBeNull();
  });
});
