import { test, expect } from "@playwright/test";

for (const width of [1280, 390]) test(`queue label follows actual start and completion at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  let submitted = false; let started = false; let completed = false;
  const chat = { id: "c", project_id: "p", title: "消息状态", selected_profile_id: "model", archived: false };
  const turn = () => ({ id: "t", status: completed ? "COMPLETED" : started ? "RUNNING" : "QUEUED", run_id: null, input_revision: 0, pending_input: null });
  await page.route("**/api/v1/**", async route => {
    const request = route.request(); const url = new URL(request.url()); const path = url.pathname;
    if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "mock" } });
    if (path.endsWith("/projects")) return route.fulfill({ json: { items: [{ id: "p", title: "状态验证", archived: false }] } });
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat] } });
    if (path.endsWith("/model-profiles")) return route.fulfill({ json: { items: [{ id: "model", label: "Mock", provider: "ollama", model: "mock", base_url: "http://localhost", credential_configured: false }] } });
    if (path.endsWith("/evidence-selection")) return route.fulfill({ json: chat });
    if (path.endsWith("/matrices")) return route.fulfill({ json: null });
    if (path.endsWith("/messages")) return route.fulfill({ json: { items: [] } });
    if (path.endsWith("/turns") && request.method() === "POST") { submitted = true; return route.fulfill({ status: 202, json: turn() }); }
    if (path.endsWith("/turns/t")) return route.fulfill({ json: turn() });
    if (path.endsWith("/events")) {
      const after = Number(url.searchParams.get("after") ?? 0);
      let body = "";
      if (submitted && started && after < 1) body += `id: 1\nevent: turn.started\ndata: {"turn_id":"t","status":"RUNNING"}\n\n`;
      if (completed && after < 2) body += `id: 2\nevent: turn.completed\ndata: {"turn_id":"t","status":"COMPLETED"}\n\n`;
      return route.fulfill({ status: 200, contentType: "text/event-stream", body });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/agent/");
  if (width === 390) await page.getByRole("button", { name: "项目与对话", exact: true }).click();
  await page.getByRole("button", { name: "消息状态", exact: true }).click();
  await page.getByLabel("消息", { exact: true }).fill("你好");
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await expect(page.getByText("已排队，等待处理…", { exact: true })).toBeVisible();
  started = true;
  await expect(page.getByText("正在处理请求并检查工具…", { exact: true })).toBeVisible();
  await expect(page.getByText("已排队，等待处理…", { exact: true })).toHaveCount(0);
  await page.screenshot({ path: `../data/queue-fix-20261118/browser/running-${width}.png`, fullPage: true });
  completed = true;
  await expect(page.locator(".turn-status")).toHaveCount(0);
  await expect(page.getByLabel("消息", { exact: true })).toBeEnabled();
});
