import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest } from "./api";

describe("apiRequest", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("attaches only the explicitly supplied bearer token", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ status: "ok" }) });
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/platform/admin/overview", "platform-token");
    const [, init] = fetchMock.mock.calls[0];
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer platform-token");
  });
  it("does not attach a token to public login requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ access_token: "x" }) });
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/auth/platform-token", "", { method: "POST", body: JSON.stringify({ username: "a" }) });
    const [, init] = fetchMock.mock.calls[0];
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });
  it("preserves API authorization errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 403, json: async () => ({ detail: "forbidden" }) }));
    await expect(apiRequest("/platform/admin/overview", "expired-token")).rejects.toMatchObject({ status: 403, message: "forbidden" });
  });
});
