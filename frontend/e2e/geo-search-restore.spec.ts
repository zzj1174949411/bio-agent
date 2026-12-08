import { test, expect } from "@playwright/test";

for (const width of [1280, 390]) test(`GEO retry and repeated chat restoration use only current search at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  let current: string | null = null;
  let submissions = 0;
  let obsoleteReads = 0;
  const events: { seq: number; id: string }[] = [];
  const chat = () => ({ id: "c1", project_id: "p1", title: "恢复 GEO 聊天", archived: false, selected_profile_id: "profile", geo_search_id: current });
  await page.route("**/api/v1/**", async route => {
    const request = route.request(); const url = new URL(request.url()); const path = url.pathname;
    if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "fixture" } });
    if (path.endsWith("/projects")) return route.fulfill({ json: { items: [{ id: "p1", title: "GEO 恢复测试", archived: false }] } });
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat()] } });
    if (path.endsWith("/model-profiles")) return route.fulfill({ json: { items: [{ id: "profile", label: "Mock", provider: "ollama", model: "mock", base_url: "http://localhost", credential_configured: false }] } });
    if (path.endsWith("/evidence-selection")) return route.fulfill({ json: chat() });
    if (path.endsWith("/matrices")) return route.fulfill({ json: null });
    if (path.endsWith("/messages")) return route.fulfill({ json: { items: [] } });
    if (path.endsWith("/events")) {
      const after = Number(url.searchParams.get("after") ?? 0);
      const body = events.filter(event => event.seq > after).map(event => `id: ${event.seq}\nevent: geo.search.updated\ndata: ${JSON.stringify({ id: event.id })}\n\n`).join("");
      return route.fulfill({ status: 200, contentType: "text/event-stream", body });
    }
    if (path.endsWith("/turns") && request.method() === "POST") {
      current = `search-${++submissions}`;
      events.push({ seq: submissions, id: current });
      return route.fulfill({ status: 202, json: { id: `turn-${submissions}`, status: "WAITING_USER", run_id: null, pending_input: null, input_revision: 0 } });
    }
    if (path.includes("/geo/searches/")) {
      const id = path.split("/").at(-1);
      if (id !== current) { obsoleteReads++; return route.fulfill({ status: 404, json: { detail: { code: "GEO_SEARCH_NOT_FOUND" } } }); }
      return route.fulfill({ json: { id, status: "AWAITING_SELECTION", revision: 3, query: { text: `当前查询 ${submissions}` }, items: [], result_count: 0, total: 0, source_id: null, next_page_token: null, error_code: null } });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/agent/");
  if (width === 390) await page.getByRole("button", { name: "项目与对话", exact: true }).click();
  await page.getByRole("button", { name: "恢复 GEO 聊天", exact: true }).click();
  for (const number of [1, 2]) {
    await page.getByRole("textbox", { name: "消息" }).fill(`搜索 lung cancer 第${number}次`);
    await page.getByRole("button", { name: "发送", exact: true }).click();
    await expect(page.getByText(`当前查询 ${number}`, { exact: true })).toBeVisible();
  }
  for (let n = 0; n < 2; n++) {
    await page.reload();
    if (width === 390) await page.getByRole("button", { name: "项目与对话", exact: true }).click();
    await page.getByRole("button", { name: "恢复 GEO 聊天", exact: true }).click();
    await expect(page.getByText("当前查询 2", { exact: true })).toBeVisible();
    await expect(page.getByText("无法核验当前对话资源，请检查连接。", { exact: true })).toHaveCount(0);
    await expect(page.locator(".chat-workspace > .error")).toHaveCount(0);
    await expect.poll(() => obsoleteReads).toBe(0);
  }
  await page.screenshot({ path: `../data/geo-restore-20261117/browser/restore-${width}.png`, fullPage: true });
});
