import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { AccessControlPage } from "./AccessControlPage";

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
  api.mockResolvedValueOnce([{id:"room-1",building_id:"building-1",code:"A-101"}]);
  api.mockResolvedValueOnce([{id:"person-1",name:"Alice",person_type:"tenant",organization_id:"org-1",is_active:true}]);
  api.mockResolvedValueOnce([{id:"credential-1",person_id:"person-1",room_id:"room-1",credential_code:"AABBCCDDEEFF001122334455",status:"active",created_at:"2026-01-01T00:00:00Z"}]);
  api.mockResolvedValueOnce([{id:"log-1",credential_id:"credential-1",room_id:"room-1",person_id:"person-1",action:"granted",occurred_at:"2026-01-01T10:00:00Z"}]);
}
describe("AccessControlPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});

  it("masks credential codes by default and supports deliberate reveal",async()=>{
    mockData();
    render(<AccessControlPage/>);
    expect((await screen.findAllByText("Alice")).length).toBeGreaterThan(0);
    expect(screen.getByText("AABB••••••••4455")).toBeTruthy();
    fireEvent.click(screen.getByRole("button",{name:"显示"}));
    expect(screen.getByText("AABBCCDDEEFF001122334455")).toBeTruthy();
    expect(screen.getByText("允许")).toBeTruthy();
    expect(api.mock.calls.map(x=>x[0])).toEqual([
      "/organizations","/buildings","/rooms","/persons","/access/credentials","/access/logs",
    ]);
  });

  it("allows staff to view access logs but hides credential issue and revoke controls",async()=>{
    setRole("STAFF");
    mockData();
    render(<AccessControlPage/>);
    expect((await screen.findAllByText("Alice")).length).toBeGreaterThan(0);
    expect(screen.queryByText("签发门禁凭证")).toBeNull();
    expect(screen.queryByRole("button",{name:"撤销"})).toBeNull();
  });
});
