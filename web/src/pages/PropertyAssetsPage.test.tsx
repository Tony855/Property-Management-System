import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { PropertyAssetsPage } from "./PropertyAssetsPage";

vi.mock("../auth/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../lib/api", () => ({ apiRequest: vi.fn() }));

const api = vi.mocked(apiRequest);
const auth = vi.mocked(useAuth);

function setRole(role: string) {
  auth.mockReturnValue({
    session: { kind: "tenant", token: "tenant-token", expiresIn: 1800, expiresAt: Date.now() + 1800000, role, tenantId: "tenant-1", tenantSlug: "tenant" },
    loginPlatform: vi.fn(), loginTenant: vi.fn(), logout: vi.fn(),
  });
}

describe("PropertyAssetsPage", () => {\n  afterEach(() => cleanup());
  beforeEach(() => {
    api.mockReset();
    setRole("TENANT_OWNER");
  });

  it("loads organizations, buildings and rooms into the asset register", async () => {
    api.mockResolvedValueOnce([{ id: "org-1", name: "Central Garden", org_type: "property", price_per_person: 0 }]);
    api.mockResolvedValueOnce([{ id: "building-1", organization_id: "org-1", name: "Tower A", code: "A" }]);
    api.mockResolvedValueOnce([{ id: "room-1", building_id: "building-1", code: "1201", floor: 12, area_sqm: 80, monthly_rent: 450, status: "vacant" }]);

    render(<PropertyAssetsPage/>);
    expect((await screen.findAllByText("Central Garden")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Tower A").length).toBeGreaterThan(0);
    expect(screen.getByText("1201")).toBeTruthy();
    expect(screen.getByText("450.00")).toBeTruthy();
    expect(api).toHaveBeenCalledTimes(3);
    expect(api.mock.calls.map(x => x[0])).toEqual(["/organizations", "/buildings", "/rooms"]);
  });

  it("keeps read access for staff while hiding create forms", async () => {
    setRole("STAFF");
    api.mockResolvedValueOnce([{ id: "org-2", name: "Staff scoped project", org_type: "property", price_per_person: 0 }]);
    api.mockResolvedValueOnce([]);
    api.mockResolvedValueOnce([]);
    render(<PropertyAssetsPage/>);
    expect(await screen.findByRole("option", { name: "Staff scoped project" })).toBeTruthy();
    expect(screen.queryByText("新增组织")).toBeNull();
    expect(screen.queryByText("新增楼栋")).toBeNull();
    expect(screen.queryByText("新增房间/单元")).toBeNull();
  });
});
