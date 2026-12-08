import { test, expect } from "@playwright/test";

for (const width of [1280, 390]) test(`new answers remain visible after a long GEO result at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  let submitted = false, more = false, completed = false;
  const chat = { id: "c", project_id: "p", title: "长结果聊天", archived: false, selected_profile_id: "model", geo_search_id: "search" };
  const old = { id: "old", turn_id: "old-turn", role: "assistant", content: "GEO 搜索完成", partial: false, dataset_ids: [] };
  const saved = { id: "saved", turn_id: "saved-turn", role: "assistant", content: "搜索后的已有回复", partial: false, dataset_ids: [] };
  const events = () => [
    { seq: 1, kind: "message.completed", payload: { message_id: "old", turn_id: "old-turn", role: "assistant", text: old.content } },
    { seq: 2, kind: "geo.search.updated", payload: { id: "search", turn_id: "old-turn" } },
    { seq: 3, kind: "message.completed", payload: { message_id: "saved", turn_id: "saved-turn", role: "assistant", text: saved.content } },
    ...(submitted ? [
      { seq: 4, kind: "message.completed", payload: { message_id: "question", turn_id: "new-turn", role: "user", text: "新问题" } },
      { seq: 5, kind: "turn.started", payload: { turn_id: "new-turn" } },
      { seq: 6, kind: "message.delta", payload: { message_id: "answer", turn_id: "new-turn", role: "assistant", text: "最新回复正在显示" } },
    ] : []),
    ...(more ? [{ seq: 7, kind: "message.delta", payload: { message_id: "answer", turn_id: "new-turn", role: "assistant", text: "，继续生成" } }] : []),
    ...(completed ? [
      { seq: 8, kind: "message.completed", payload: { message_id: "answer", turn_id: "new-turn", role: "assistant", text: "最新回复完整完成" } },
      { seq: 9, kind: "turn.completed", payload: { turn_id: "new-turn" } },
    ] : []),
  ];
  await page.route("**/api/v1/**", async route => {
    const request = route.request(), url = new URL(request.url()), path = url.pathname;
    if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "mock" } });
    if (path.endsWith("/projects")) return route.fulfill({ json: { items: [{ id: "p", title: "可见性测试", archived: false }] } });
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat] } });
    if (path.endsWith("/model-profiles")) return route.fulfill({ json: { items: [{ id: "model", label: "Mock", provider: "ollama", model: "mock", base_url: "http://localhost", credential_configured: false }] } });
    if (path.endsWith("/evidence-selection")) return route.fulfill({ json: chat });
    if (path.endsWith("/matrices")) return route.fulfill({ json: null });
    if (path.endsWith("/messages")) return route.fulfill({ json: { items: [saved, old] } });
    if (path.endsWith("/geo/searches/search")) return route.fulfill({ json: {
      id: "search", status: "AWAITING_SELECTION", revision: 3, query: { text: "old long GEO search" }, result_count: 10, total: 10, source_id: null,
      items: Array.from({ length: 10 }, (_, index) => ({ source_id: `GSE${100 + index}`, title: `study ${index}`, summary: "A long biological description of lung cancer. ".repeat(70), organisms: ["Homo sapiens"], platforms: [], sample_count: 12, analysis_readiness: "NEEDS_INSPECTION", source_uri: "https://www.ncbi.nlm.nih.gov/geo/" })),
    } });
    if (path.endsWith("/turns") && request.method() === "POST") { submitted = true; return route.fulfill({ status: 202, json: { id: "new-turn", status: "QUEUED", run_id: null, input_revision: 0, pending_input: null } }); }
    if (path.includes("/turns/")) return route.fulfill({ json: { id: path.split("/").at(-1), status: path.endsWith("new-turn") && !completed ? "RUNNING" : "COMPLETED", run_id: null, input_revision: 0, pending_input: null } });
    if (path.endsWith("/events")) return route.fulfill({ status: 200, contentType: "text/event-stream", body: events().filter(e => e.seq > Number(url.searchParams.get("after") ?? 0)).map(e => `id: ${e.seq}\nevent: ${e.kind}\ndata: ${JSON.stringify(e.payload)}\n\n`).join("") });
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/agent/");
  if (width === 390) await page.getByRole("button", { name: "项目与对话", exact: true }).click();
  await page.getByRole("button", { name: "长结果聊天", exact: true }).click();
  await expect(page.getByText(saved.content, { exact: true })).toBeInViewport();
  await page.getByLabel("消息", { exact: true }).fill("新问题");
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await expect(page.getByText("最新回复正在显示", { exact: true })).toBeInViewport();
  const timeline = page.locator(".timeline");
  await timeline.evaluate(element => { element.scrollTop = 100; });
  await expect(page.getByRole("button", { name: "查看最新消息" })).toBeVisible();
  more = true;
  await expect(page.getByText("最新回复正在显示，继续生成", { exact: true })).toHaveCount(1);
  expect(await timeline.evaluate(element => element.scrollTop)).toBeLessThan(150);
  await page.getByRole("button", { name: "查看最新消息" }).click();
  await expect(page.getByText("最新回复正在显示，继续生成", { exact: true })).toBeInViewport();
  completed = true;
  await expect(page.getByText("最新回复完整完成", { exact: true })).toBeInViewport();
  await expect(page.getByRole("region", { name: "GEO 搜索结果" })).toHaveCount(1);
  await page.screenshot({ path: `../data/chat-context-20261118/browser/visible-${width}.png`, fullPage: true });
});
