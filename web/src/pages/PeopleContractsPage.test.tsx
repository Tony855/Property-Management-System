import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { PeopleContractsPage } from "./PeopleContractsPage";

vi.mock("../auth/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../lib/api", () => ({ apiRequest: vi.fn() }));

const api = vi.mocked(apiRequest);
const auth = vi.mocked(useAuth);
function setRole(role: string) {
  auth.mockReturnValue({
    session: { kind: "tenant", token: "tenant-token", expiresIn: 1800, expiresAt: Date.now()+1800000, role, tenantId: "tenant-1", tenantSlug: "tenant" },
    loginPlatform: vi.fn(), loginTenant: vi.fn(), logout: vi.fn(),
  });
}
function mockData() {
  api.mockResolvedValueOnce([{ id: "org-1", name: "Central Property", org_type: "property" }]);
  api.mockResolvedValueOnce([{ id: "building-1", organization_id: "org-1", name: "Tower A" }]);
  api.mockResolvedValueOnce([{ id: "room-1", building_id: "building-1", code: "A-101", status: "vacant", monthly_rent: 500 }]);
  api.mockResolvedValueOnce([{ id: "person-1", name: "Alice", phone: "12345", person_type: "tenant", organization_id: "org-1", is_active: true }]);
  api.mockResolvedValueOnce([{ id: "contract-1", room_id: "room-1", person_id: "person-1", start_date: "2026-01-01", monthly_rent: 500, deposit: 500, status: "active" }]);
  api.mockResolvedValueOnce([{ id: "invoice-0001", invoice_type: "RENT", room_id: "room-1", person_id: "person-1", period: "2026-01", amount_usd: 500, paid_amount_usd: 0, status: "pending" }]);
}

describe("PeopleContractsPage", () => {
  afterEach(() => cleanup());
  beforeEach(() => { api.mockReset(); setRole("TENANT_OWNER"); });

  it("loads people, rental contracts and invoices within the selected organization", async () => {
    mockData();
    render(<PeopleContractsPage/>);
    expect((await screen.findAllByText("Alice")).length).toBeGreaterThan(0);
    expect(screen.getByText("2026-01-01 – 无固定结束日")).toBeTruthy();
    expect(screen.getByText("invoice-0001")).toBeTruthy();
    expect(api.mock.calls.map(x => x[0])).toEqual([
      "/organizations", "/buildings", "/rooms", "/persons", "/contracts", "/invoices",
    ]);
  });

  it("allows staff to read their scoped records but hides write forms", async () => {
    setRole("STAFF");
    mockData();
    render(<PeopleContractsPage/>);
    expect((await screen.findAllByText("Alice")).length).toBeGreaterThan(0);
    expect(screen.queryByText("新增人员档案")).toBeNull();
    expect(screen.queryByText("创建租赁合同")).toBeNull();
    expect(screen.queryByText("生成租金账单")).toBeNull();
  });
});
