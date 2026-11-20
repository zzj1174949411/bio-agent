import { expect, test } from "@playwright/test";

for (const width of [1280, 390]) {
  test(`Jev settings and normal sending at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 920 });
    const conversation = {
      id: "chat", project_id: "project", title: "论文对话", archived: false,
      selected_profile_id: "generator", selected_knowledge_base_ids: [],
    };
    const profile = {
      id: "generator", label: "生成模型", provider: "ollama", model: "fixture", base_url: "http://localhost",
      credential_configured: false,
    };
    let enabled = false;
    let configured = false;
    let model = "jev-1.14.0";
    let revision = 1;
    let sent = false;
    const turn = () => ({
      id: "turn", status: "COMPLETED", run_id: null, input_revision: 0, pending_input: null,
      routing: {
        route: "llm", source: enabled && configured ? "jev" : "legacy",
        reason_code: enabled && configured ? "JEV_INTENT" : "JEV_MISSING_CREDENTIAL",
      },
    });
    const settings = () => ({
      provider: "typesafe", enabled, model, revision, credential_configured: configured,
      status: !enabled ? "disabled" : configured ? "configured" : "missing_credential",
      credential_cleanup_pending: false,
    });
    await page.route("**/api/v1/**", async route => {
      const url = new URL(route.request().url());
      const method = route.request().method();
      const path = url.pathname;
      if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "fixture" } });
      if (path.endsWith("/owner-session")) return route.fulfill({ status: 204 });
      if (path.endsWith("/jev-routing/credential") && method === "PUT") {
        expect(route.request().headers()["x-csrf-token"]).toBe("fixture");
        expect(route.request().postDataJSON()).toEqual({ key: "playwright-fixture", expected_revision: revision });
        configured = true;
        revision++;
        return route.fulfill({ json: settings() });
      }
      if (path.endsWith("/jev-routing")) {
        if (method === "PATCH") {
          const next = route.request().postDataJSON();
          expect(next.expected_revision).toBe(revision);
          enabled = next.enabled;
          model = next.model;
          revision++;
        }
        return route.fulfill({ json: settings() });
      }
      if (path.endsWith("/projects")) return route.fulfill({
        json: { items: [{ id: "project", title: "论文项目", archived: false }] },
      });
      if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [conversation] } });
      if (path.endsWith("/model-profiles")) return route.fulfill({ json: { items: [profile] } });
      if (path.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (path.endsWith("/evidence-selection")) return route.fulfill({ json: conversation });
      if (path.endsWith("/messages")) return route.fulfill({ json: { items: sent ? [{
        id: "message", role: "user", content: "What is an MA plot?", dataset_ids: [],
        partial: false, turn_id: "turn",
      }] : [] } });
      if (path.endsWith("/turns") && method === "POST") {
        expect(route.request().postDataJSON().text).toBe("What is an MA plot?");
        sent = true;
        return route.fulfill({ status: 202, json: turn() });
      }
      if (path.endsWith("/turns/turn")) return route.fulfill({ json: turn() });
      if (path.endsWith("/latest") || path.endsWith("/matrices")) return route.fulfill({ body: "null" });
      return route.fulfill({ json: { items: [] } });
    });
    await page.goto("/agent/");
    async function openSidebar() {
      if (width < 900) await page.getByRole("button", { name: "项目与对话" }).click();
    }
    await openSidebar();
    await page.getByRole("button", { name: "设置", exact: true }).click();
    await expect(page.getByText("Jev 已关闭，将使用原路由。")).toBeVisible();
    await page.getByLabel("启用 Jev 意图路由").check();
    await page.getByLabel("Jev 型号").selectOption("jev-1.13.0");
    await page.getByRole("button", { name: "保存 Jev 设置" }).click();
    await expect(page.getByText("缺少 TypeSafe 凭据，将使用原路由。")).toBeVisible();
    const key = page.getByLabel("TypeSafe API Key");
    await key.fill("playwright-fixture");
    await page.getByRole("button", { name: "保存 TypeSafe 凭据" }).click();
    await expect(page.getByText("Jev 已配置。")).toBeVisible();
    await expect(key).toHaveValue("");
    await page.getByRole("button", { name: "返回聊天" }).click();
    await openSidebar();
    await page.getByRole("button", { name: "论文对话", exact: true }).click();
    await page.getByLabel("消息").fill("What is an MA plot?");
    await page.getByRole("button", { name: "发送" }).click();
    await expect(page.getByText("Jev · 普通回答")).toBeVisible();
    await expect(page.getByRole("option", { name: /jev-1/ })).toHaveCount(0);
    await page.reload();
    await openSidebar();
    await page.getByRole("button", { name: "论文对话", exact: true }).click();
    await expect(page.getByText("Jev · 普通回答")).toBeVisible();
  });
}
