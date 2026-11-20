import { expect, test } from "@playwright/test";

for (const width of [1280, 390]) test(`workflow confirmation and results at ${width}px`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: 900 });
  const chat = { id: "chat", project_id: "project", title: "复现对话", archived: false,
    selected_profile_id: "model", selected_knowledge_base_ids: [] };
  const plan = { sha256: "approved-digest", steps: [{
    tool_id: "deseq2", tool_version: "1.50.2",
    step: { id: "fit", title: "拟合差异表达模型", depends_on: [], input: { kind: "raw_counts" },
      tool: { method_evidence: ["source"] },
      comparison: { numerator: "AD", denominator: "Control", factor: "condition" },
      options: { alpha: 0.05, lfc_shrink: false },
      outputs: [{ id: "table", name: "all_results.csv", kind: "table" }],
    },
  }] };
  let approved = false;
  let approvalRequests = 0;
  let completed = false;
  let returnStale = false;
  function snapshot(stale = false) {
    const state = stale || !approved ? "PENDING" : completed ? "COMPLETED" : "RUNNING";
    return {
      id: "workflow", conversation_id: "chat", title: "论文分析工作流",
      revision: 3, state_version: state === "PENDING" ? 1 : completed ? 4 : 2,
      status: state === "PENDING" ? "AWAITING_APPROVAL" : state, cancel_requested: false, plan,
      steps: [{ step_id: "fit", state, qc_status: state === "COMPLETED" ? "PASS" : null,
        artifacts: state === "COMPLETED" ? [{
          output_id: "table", artifact_id: "result", run_id: "child", sha256: "fixture",
        }] : [], error_code: null }],
    };
  }
  await page.route("**/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "fixture" } });
    if (path.endsWith("/projects")) return route.fulfill({ json: {
      items: [{ id: "project", title: "论文复现", archived: false }],
    } });
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat] } });
    if (path.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
    if (path.endsWith("/latest")) return route.fulfill({ json: snapshot(returnStale) });
    if (path.endsWith("/workflow/approve")) {
      expect(route.request().postDataJSON()).toEqual({ revision: 3, sha256: "approved-digest" });
      approvalRequests++;
      approved = true;
      return route.fulfill({ json: snapshot() });
    }
    if (path.endsWith("/artifacts/result")) return route.fulfill({
      contentType: "text/csv", body: "feature_id,padj\nGENE_1,0.01\n",
    });
    return route.fulfill({ json: { items: [] } });
  });
  async function openChat() {
    if (width < 900) await page.getByRole("button", { name: "项目与对话" }).click();
    await expect(page.getByRole("button", { name: "论文复现", exact: true })).toHaveAttribute("aria-expanded", "true");
    await page.getByRole("button", { name: "复现对话", exact: true }).click();
  }
  await page.goto("/agent/");
  await openChat();
  const approval = page.getByRole("button", { name: "批准工作流", exact: true });
  await expect(approval).toBeDisabled();
  await expect(page.getByText("DESeq2 1.50.2")).toBeVisible();
  await expect(page.getByText(/方法依据来自 1 组/)).toBeVisible();
  expect(approvalRequests).toBe(0);
  await page.getByLabel("我已核对工作流方案").check();
  await approval.click();
  await expect(page.getByText("执行中 · 0/1 步")).toBeVisible();
  completed = true;
  await expect(page.getByText("工作流完成 · 1/1 步")).toBeVisible();
  returnStale = true;
  const stale = page.waitForResponse(response => response.url().endsWith("/latest"));
  await stale;
  await expect(approval).toHaveCount(0);
  await expect(page.getByText(/质量检查通过/)).toBeVisible();
  returnStale = false;
  await page.reload();
  await openChat();
  await expect(page.getByText("工作流完成 · 1/1 步")).toBeVisible();
  expect(approvalRequests).toBe(1);
  await page.getByRole("button", { name: "打开 all_results.csv" }).click();
  await expect(page.getByRole("cell", { name: "GENE_1" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  await page.screenshot({ path: info.outputPath(`workflow-${width}.png`) });
});
