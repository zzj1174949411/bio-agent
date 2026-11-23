import { expect, test } from "@playwright/test";

for (const width of [1280, 390]) {
  test(`direct analysis approval and figures at ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 900 });
    const chat = { id: "chat", project_id: "project", title: "数据分析", archived: false,
      selected_profile_id: null, selected_knowledge_base_ids: [] };
    const digest = "a".repeat(64);
    const draft = {
      id: "run", digest, created_at: "2026-11-20T00:00:00Z", status: "AWAITING_APPROVAL",
      plan: { kind: "limma-voom", numerator: "Treated", denominator: "Control",
        batch: "batch", factor: "condition", alpha: 0.05 },
      input_hashes: { counts: digest, metadata: digest, gene_sets: digest },
      summary: null, error: null, artifacts: [],
    };
    const complete = { ...draft, status: "COMPLETED", summary: { tested_genes: 100 },
      artifacts: [{ name: "pca_batch_corrected.png", sha256: digest, size: 68 },
        { name: "report.html", sha256: digest, size: 100 }] };
    let requests = 0;
    let submitted = false;
    await page.route("**/api/v1/**", async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith("/bootstrap")) return route.fulfill({ json: { csrf_token: "test" } });
      if (path.endsWith("/projects")) return route.fulfill({ json: {
        items: [{ id: "project", title: "科研项目", archived: false }],
      } });
      if (path.endsWith("/conversations")) return route.fulfill({ json: { items: [chat] } });
      if (path.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (path.endsWith("/research/papers")) return route.fulfill({ json: {
        items: [{ id: "law-rnaseq123-v2", doi: "10.12688/f1000research.9005.2", version: "2",
          citation: "Law et al. RNAseq123", article: "https://f1000research.com/articles/5-1408/v2",
          pdf: "https://f1000research.com/articles/5-1408/v2", accession: "GSE63310",
          preparation: "9 个样本", sources: [],
          targets: [{ id: "1a", label: "Figure 1A", page: 7, method: "edgeR",
            comparison: "比对文中密度", reference: "https://f1000research.com/articles/5-1408/v2" }],
        }],
      } });
      if (path.endsWith("/research/public")) {
        expect(new URL(route.request().url()).searchParams.get("q")).toBe("GRCh38");
        return route.fulfill({ json: {
          unavailable: [],
          items: [{
            source_id: "ensembl-vep-115-grch38", accession: "VEP release/115", provider: "Ensembl",
            title: "人类 GRCh38 示例位点", url: "https://www.ensembl.org/",
            files: "VCF", preparation: "直接使用", importable: true,
          }],
        } });
      }
      if (path.endsWith("/research/history")) return route.fulfill({ json: requests ? [complete] : [] });
      if (path.endsWith("/research") && route.request().method() === "POST") {
        expect(route.request().postData()).toContain('"batch":"batch"');
        expect(route.request().postData()).toContain('name="gene_sets"');
        submitted = true;
        return route.fulfill({ json: draft, status: 201 });
      }
      if (path.endsWith("/approve")) {
        expect(route.request().postDataJSON()).toEqual({ digest });
        requests++;
        return route.fulfill({ json: { ...draft, status: "QUEUED" }, status: 202 });
      }
      if (path.endsWith("/research/run")) return route.fulfill({ json: complete });
      if (path.endsWith("/pca_batch_corrected.png")) return route.fulfill({
        contentType: "image/png",
        body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMBAAGds1oAAAAASUVORK5CYII=", "base64"),
      });
      return route.fulfill({ json: { items: [] } });
    });
    async function openResearch() {
      if (width < 900) await page.getByRole("button", { name: "项目与对话" }).click();
      await page.getByRole("button", { name: "数据分析", exact: true }).click();
      await page.getByRole("button", { name: "分析流程", exact: true }).click();
    }
    await page.goto("/agent/");
    await openResearch();
    const method = page.getByLabel("分析方法");
    await expect(method.locator("option")).toHaveCount(9);
    await method.selectOption("batch");
    await expect(page.getByLabel("批次列", { exact: true })).toBeVisible();
    await expect(page.getByLabel("比较组")).toHaveCount(0);
    await method.selectOption("scrna");
    await expect(page.getByLabel("matrix.mtx")).toBeVisible();
    await expect(page.getByLabel("聚类分辨率")).toBeVisible();
    await method.selectOption("pathway");
    await expect(page.getByLabel("差异统计表")).toBeVisible();
    await method.selectOption("spatial");
    await expect(page.getByLabel("组织坐标 CSV")).toBeVisible();
    await expect(page.getByLabel("表达图基因")).toBeVisible();
    await method.selectOption("proteomics");
    await expect(page.getByLabel("蛋白丰度表")).toBeVisible();
    await expect(page.getByLabel("标准化")).toHaveValue("median");
    await expect(page.getByLabel("批次列（可选）")).toHaveCount(0);
    await method.selectOption("genome");
    await expect(page.getByLabel("变异文件 VCF")).toBeVisible();
    await page.getByLabel("关键词或 accession").fill("GRCh38");
    await page.getByRole("button", { name: "查找公开数据" }).click();
    await expect(page.getByRole("link", { name: "人类 GRCh38 示例位点" })).toBeVisible();
    await expect(page.getByRole("button", { name: "导入并生成待审计划" })).toBeEnabled();
    await page.getByLabel("仅保留 PASS 位点").check();
    await expect(page.getByRole("button", { name: "导入并生成待审计划" })).toHaveCount(0);
    await method.selectOption("paper");
    await expect(page.getByText(/正式 v2.*GSE63310/)).toBeVisible();
    await page.getByText("查看 1 项逐图判定标准").click();
    await expect(page.getByText("Figure 1A", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "准备原数据并生成待审计划" })).toBeEnabled();
    await method.selectOption("limma-voom");
    const fixture = (name: string) => ({ name, mimeType: "text/plain", buffer: Buffer.from("test") });
    await page.getByLabel("基因计数矩阵").setInputFiles(fixture("counts.csv"));
    await page.getByLabel("样本信息表").setInputFiles(fixture("samples.csv"));
    await page.getByLabel("通路基因集 GMT").setInputFiles(fixture("sets.gmt"));
    await page.getByLabel("批次列（可选）").fill("batch");
    await page.getByLabel("比较组").fill("Treated");
    await page.getByLabel("对照组").fill("Control");
    await page.getByRole("button", { name: "生成待审计划" }).click();
    const approve = page.getByRole("button", { name: "批准并运行" });
    await expect(approve).toBeDisabled();
    expect(submitted).toBe(true);
    expect(requests).toBe(0);
    await page.getByLabel("我已核对输入和参数").check();
    await approve.click();
    await expect(page.getByText("计算完成", { exact: true })).toBeVisible();
    await expect(page.getByRole("img", { name: "pca_batch_corrected.png" })).toBeVisible();
    await expect(page.getByRole("link", { name: "打开分析报告" })).toHaveAttribute("href", /report\.html$/);
    await page.reload();
    await openResearch();
    await page.getByRole('region', { name: '分析流程', exact: true }).evaluate(element => { element.scrollTop = 0; });
    await expect(page.getByLabel('运行历史')).toBeInViewport();
    await expect(page.getByText("计算完成", { exact: true })).toBeVisible();
    expect(requests).toBe(1);
    await page.getByText('新建分析', { exact: true }).click();
    await expect(method).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.screenshot({ path: info.outputPath(`analysis-${width}.png`) });
  });
}
