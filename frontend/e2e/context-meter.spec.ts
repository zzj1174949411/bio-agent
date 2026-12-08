import { test, expect } from "@playwright/test";

for (const width of [1280, 390]) test(`context meter previews drafts and model changes at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  let chat = { id: "c", project_id: "p", title: "额度测试", archived: false, selected_profile_id: "large" };
  let turns = 0, previews = 0, failOnce = false, compactions = 0;
  await page.route("**/api/v1/**", async route => {
    const request = route.request(), path = new URL(request.url()).pathname;
    if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "mock" } });
    if (path.endsWith("/owner-session")) return route.fulfill({ status: 204 });
    if (path.endsWith("/projects")) return route.fulfill({ json: { items: [{ id: "p", title: "上下文验收", archived: false }] } });
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat] } });
    if (path.endsWith("/conversations/c") && request.method() === "PATCH") {
      chat = { ...chat, ...request.postDataJSON() }; return route.fulfill({ json: chat });
    }
    if (path.endsWith("/model-profiles")) return route.fulfill({ json: { items: [
      { id: "large", revision: 1, label: "官方", provider: "deepseek", model: "deepseek-flash", base_url: "https://api.deepseek.com", credential_configured: true },
      { id: "unknown", revision: 1, label: "本地未知", provider: "ollama", model: "local", base_url: "http://localhost", credential_configured: false },
    ] } });
    if (path.endsWith("/compact")) {
      compactions++;
      return route.fulfill({ json: { status: "SUCCEEDED", before_tokens: 120000, after_tokens: 30000, summary_revision: 1 } });
    }
    if (path.endsWith("/context")) {
      previews++;
      if (failOnce) { failOnce = false; return route.fulfill({ status: 503, json: { detail: { code: "CONTEXT_UNAVAILABLE" } } }); }
      const body = request.postDataJSON(), unknown = body.profile_id === "unknown", ratio = body.text ? 0.8 : compactions ? 0.23 : 0.25;
      return route.fulfill({ json: {
        profile_id: body.profile_id, profile_revision: 1, model: unknown ? "local" : "deepseek-flash", provider: unknown ? "ollama" : "deepseek", phase: "preview",
        estimated: true, estimation_method: "utf8_conservative_v1", estimated_input_tokens: Math.round(ratio * 131072),
        breakdown: { system: 4096, history: 24576, geo: 2048, tools: 2048 },
        context_window: unknown ? null : 1048576, capacity_source: unknown ? "unknown" : "deepseek_official", capacity_checked_at: "2026-11-18",
        app_input_budget: 131072, effective_input_budget: 131072, output_reserve: 8192, safety_headroom: 4096,
        ratio: unknown ? null : ratio, compression_threshold: 104857, compression_enabled: true,
        threshold_reached: ratio >= 0.8, over_budget: false, request_hash: "fixture", message_count: 21, summary_revision: compactions ? 1 : null,
      } });
    }
    if (path.endsWith("/evidence-selection")) return route.fulfill({ json: chat });
    if (path.endsWith("/matrices")) return route.fulfill({ json: null });
    if (path.endsWith("/messages")) return route.fulfill({ json: { items: [] } });
    if (path.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
    if (path.endsWith("/turns") && request.method() === "POST") turns++;
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/agent/");
  if (width < 900) await page.getByRole("button", { name: "项目与对话", exact: true }).click();
  await page.getByRole("button", { name: "额度测试", exact: true }).click();
  await page.getByRole("button", { name: "上下文额度：25%，估算" }).click();
  const details = page.getByRole("region", { name: "上下文额度详情" });
  await expect(details).toBeInViewport();
  await expect(details).toContainText("1,048,576");
  await expect(details).toContainText("131,072");
  await expect(details).toContainText(/达到阈值[时后]自动压缩/);
  await page.getByRole("button", { name: "压缩当前聊天", exact: true }).click();
  await expect(details).toContainText("120,000 → 30,000");
  await expect(page.getByRole("button", { name: "上下文额度：23%，估算" })).toBeVisible();
  await page.screenshot({ path: `../data/task80-7/browser/context-${width}.png`, fullPage: true });
  await page.getByRole("button", { name: "关闭额度详情" }).click();
  await page.getByLabel("消息", { exact: true }).fill("新的草稿不会发送给模型");
  await expect(page.getByRole("button", { name: "上下文额度：80%，估算" })).toBeVisible();
  await page.getByLabel("本轮模型", { exact: true }).selectOption("unknown");
  await expect(page.getByRole("button", { name: "上下文容量未知" })).toBeVisible();
  failOnce = true;
  await page.getByLabel("消息", { exact: true }).fill("计量失败可重试");
  await page.getByRole("button", { name: "上下文计量失败，点击重试" }).click();
  await expect(page.getByRole("button", { name: "上下文容量未知" })).toBeVisible();
  await expect(page.getByLabel("消息", { exact: true })).toHaveValue("计量失败可重试");
  expect(turns).toBe(0);
  expect(compactions).toBe(1);
  expect(previews).toBeGreaterThanOrEqual(4);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
