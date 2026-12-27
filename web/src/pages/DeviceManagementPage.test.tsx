import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";
import { DeviceManagementPage } from "./DeviceManagementPage";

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

describe("DeviceManagementPage", () => {
  beforeEach(() => {
    api.mockReset();
    setRole("TENANT_OWNER");
  });

  it("registers a device and displays its one-time key without putting it in the list", async () => {
    api.mockResolvedValueOnce([]);
    api.mockResolvedValueOnce({
      id: "device-1", device_uid: "WATER-METER-001", device_type: "WATER_METER",
      name: "Main water meter", status: "ACTIVE", is_online: false,
      heartbeat_count: 0, has_device_key: true, api_key_version: 1,
      device_api_key: "one-time-secret-value",
    });
    api.mockResolvedValueOnce([{
      id: "device-1", device_uid: "WATER-METER-001", device_type: "WATER_METER",
      name: "Main water meter", status: "ACTIVE", is_online: false,
      heartbeat_count: 0, has_device_key: true, api_key_version: 1,
    }]);

    render(<DeviceManagementPage/>);
    await screen.findByText("暂无设备，请先登记设备。");
    fireEvent.change(screen.getByLabelText("设备唯一标识"), { target: { value: "WATER-METER-001" } });
    fireEvent.change(screen.getByLabelText("设备名称"), { target: { value: "Main water meter" } });
    fireEvent.click(screen.getByRole("button", { name: "登记设备并签发密钥" }));

    expect(await screen.findByText("one-time-secret-value")).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Main water meter")).toBeTruthy());
    expect(screen.queryByText("api_key_hash")).toBeNull();
    expect(api).toHaveBeenCalledTimes(3);
    expect(api.mock.calls[1][0]).toBe("/tenant/devices");
    expect(api.mock.calls[1][2]?.method).toBe("POST");
  });

  it("blocks staff from viewing device credentials and management controls", () => {
    setRole("STAFF");
    render(<DeviceManagementPage/>);
    expect(screen.getByText("当前账号没有设备管理权限。")).toBeTruthy();
    expect(api).not.toHaveBeenCalled();
  });
});
