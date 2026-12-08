import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { applicationApiBase } from "../../apps/links";
import { createJevRoutingApi, type JevSettings as Settings } from "../../api/jevRouting";
import { JevSettings } from "./JevSettings";

const disabled: Settings = {
  provider: "typesafe", enabled: false, model: "jev-1.14.0", revision: 1,
  credential_configured: false, credential_cleanup_pending: false, status: "disabled",
};

afterEach(() => vi.unstubAllGlobals());

test("saves and clears a write-only credential and can disable Jev", async () => {
  const api = {
    get: vi.fn().mockResolvedValue(disabled),
    save: vi.fn()
      .mockResolvedValueOnce({ ...disabled, enabled: true, revision: 2, status: "missing_credential" })
      .mockResolvedValueOnce({ ...disabled, revision: 5 }),
    saveCredential: vi.fn().mockResolvedValue({
      ...disabled, enabled: true, revision: 3, credential_configured: true, status: "configured",
    }),
    clearCredential: vi.fn().mockResolvedValue({
      ...disabled, enabled: true, revision: 4, status: "missing_credential",
    }),
  };
  render(<JevSettings api={api} />);
  await screen.findByText("Jev 已关闭，将使用原路由。");
  fireEvent.click(screen.getByLabelText("启用 Jev 意图路由"));
  fireEvent.click(screen.getByRole("button", { name: "保存 Jev 设置" }));
  await screen.findByText("缺少 TypeSafe 凭据，将使用原路由。");
  const key = screen.getByLabelText("TypeSafe API Key");
  expect(key).toHaveAttribute("type", "password");
  fireEvent.change(key, { target: { value: "synthetic-token" } });
  fireEvent.click(screen.getByRole("button", { name: "保存 TypeSafe 凭据" }));
  expect(api.saveCredential).toHaveBeenCalledWith("synthetic-token", 2);
  await screen.findByText("Jev 已配置。");
  expect(key).toHaveValue("");
  fireEvent.click(screen.getByRole("button", { name: "清除 TypeSafe 凭据" }));
  expect(api.clearCredential).toHaveBeenCalledWith(3);
  await screen.findByText("缺少 TypeSafe 凭据，将使用原路由。");
  fireEvent.click(screen.getByLabelText("启用 Jev 意图路由"));
  fireEvent.click(screen.getByRole("button", { name: "保存 Jev 设置" }));
  await screen.findByText("Jev 已关闭，将使用原路由。");
  expect(api.save).toHaveBeenLastCalledWith({ enabled: false, model: disabled.model }, 4);
});

test("reads and mutates Jev settings on the configured API base using its CSRF token", async () => {
  const custom = applicationApiBase({ VITE_API_BASE_URL: "http://localhost:9001/custom/v1/" });
  const workbench = `${custom}/workbench`;
  const api = createJevRoutingApi(custom);
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json(disabled))
    .mockResolvedValueOnce(Response.json({ csrf_token: "custom-csrf" }))
    .mockResolvedValueOnce(Response.json({ ...disabled, credential_configured: true }));
  vi.stubGlobal("fetch", request);
  render(<JevSettings api={api}/>);
  await screen.findByText("Jev 已关闭，将使用原路由。");
  fireEvent.change(screen.getByLabelText("TypeSafe API Key"), { target: { value: "test-token" } });
  fireEvent.click(screen.getByRole("button", { name: "保存 TypeSafe 凭据" }));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(3));
  expect(request).toHaveBeenNthCalledWith(1, `${workbench}/jev-routing`, expect.any(Object));
  expect(request).toHaveBeenNthCalledWith(2, `${workbench}/bootstrap`, expect.any(Object));
  expect(request).toHaveBeenNthCalledWith(3, `${workbench}/jev-routing/credential`,
    expect.objectContaining({
      method: "PUT", cache: "no-store", headers: expect.objectContaining({ "X-CSRF-Token": "custom-csrf" }),
    }));
});
