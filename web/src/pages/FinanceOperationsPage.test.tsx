import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { FinanceOperationsPage } from "./FinanceOperationsPage";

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
const orgs=[{id:"org-1",name:"Central Company",org_type:"company"}];
const bills=[{id:"invoice-00000001",invoice_type:"rent",organization_id:"org-1",period:"2026-01",description:"January rent",amount_usd:100,paid_amount_usd:0,status:"unpaid"}];
function initialLoad(){
  api.mockResolvedValueOnce(orgs);
  api.mockResolvedValueOnce(bills);
  api.mockResolvedValueOnce([]);
}
describe("FinanceOperationsPage",()=>{
  afterEach(()=>cleanup());
  beforeEach(()=>{api.mockReset();setRole("TENANT_OWNER");});

  it("registers a cash payment and refreshes invoice balance",async()=>{
    initialLoad();
    api.mockResolvedValueOnce({id:"payment-1",invoice_id:"invoice-00000001",amount_usd:100,method:"cash",paid_at:"2026-01-10T10:00:00Z"});
    api.mockResolvedValueOnce(orgs);
    api.mockResolvedValueOnce([{...bills[0],paid_amount_usd:100,status:"paid"}]);
    api.mockResolvedValueOnce([{id:"payment-1",invoice_id:"invoice-00000001",amount_usd:100,method:"cash",paid_at:"2026-01-10T10:00:00Z"}]);

    render(<FinanceOperationsPage/>);
    expect(await screen.findByText("invoice-0000000")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("支付金额（USD）"),{target:{value:"100"}});
    fireEvent.click(screen.getByRole("button",{name:"登记收款"}));
    expect(await screen.findByText("支付已登记，账单余额和状态已刷新。")).toBeTruthy();
    expect(api.mock.calls.some(x=>x[0]==="/payments"&&x[2]?.method==="POST")).toBe(true);
  });

  it("keeps staff read-only for payment and adjustment actions",async()=>{
    setRole("STAFF");
    initialLoad();
    render(<FinanceOperationsPage/>);
    expect(await screen.findByText("invoice-0000000")).toBeTruthy();
    expect(screen.queryByText("登记账单收款")).toBeNull();
    expect(screen.queryByText("支付冲正/退款")).toBeNull();
    expect(screen.queryByText("账单金额调整")).toBeNull();
  });
});
