import { test, expect, type Locator, type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

const observed = '2026-11-12T00:00:00Z';
const nativeId = '6e8538f9-a45c-4464-9037-37cd7d9c510d';
async function backend(page: Page) {
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/control-center/snapshot')) return route.fulfill({ json: {
      observed_at: observed, sources: [{ id: 'rag', label: 'RAG 文献处理', availability: 'AVAILABLE', observed_at: observed, issue_count: 0, truncated: false }],
      counts: { FAILED: 1, SUCCEEDED: 1, WAITING: 0, RUNNING: 0, QUEUED: 0, UNKNOWN: 0, CANCELLED: 0, PREPARING: 0 },
      tasks: ['FAILED', 'SUCCEEDED'].map((status, i) => ({ id: `rag:${i}`, native_id: i ? 'completed-document' : nativeId, source_id: 'rag', kind: 'document', status, raw_status: status, stage: status, updated_at: observed, started_at: null, qc_status: null, evidence_status: 'SOURCE_RECORD' })),
    } });
    if (path.endsWith('/control-center/knowledge')) return route.fulfill({ json: {
      observed_at: observed, bases: [{ id: 'fixture', name: '研究文献', total: 2, status_counts: { READY: 1, FAILED: 1 } }], bases_truncated: false, scope_total: 2,
      status_counts: { READY: 1, FAILED: 1 }, filtered_total: 2, offset: 0, limit: 25,
      items: ['FAILED', 'READY'].map(status => ({ id: status, base_id: 'fixture', filename: `${status}-研究文献.pdf`, source_sha256: 'a'.repeat(64), created_at: observed, status, current_revision: '1', published_revision: null, parser_version: null, parse_job_id: null, parse_status: status, parse_stage: status, parse_error: null, index_revision: null, index_model: null, index_dimension: null, index_record_matches: false, index_job: null, issues: [] })),
    } });
    return route.fulfill({ json: { items: [] } });
  });
}

const luminance = (color: string) => color.match(/[\d.]+/g)!.slice(0, 3).map(Number).map(c => c / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4).reduce((s, c, i) => s + c * [.2126, .7152, .0722][i], 0);
async function readable(locator: Locator, minimum: number) {
  const paints = await locator.evaluateAll(elements => elements.map(el => {
    const style = getComputedStyle(el);
    let parent: Element | null = el, background = 'rgb(255, 255, 255)';
    while (parent) {
      const color = getComputedStyle(parent).backgroundColor;
      if (color !== 'rgba(0, 0, 0, 0)' && color !== 'transparent') { background = color; break; }
      parent = parent.parentElement;
    }
    return { text: el.textContent, size: parseFloat(style.fontSize), color: style.color, background };
  }));
  expect(paints.length).toBeGreaterThan(0);
  for (const p of paints) {
    expect(p.size, `font size: ${p.text}`).toBeGreaterThanOrEqual(minimum);
    const a = luminance(p.color), b = luminance(p.background);
    expect((Math.max(a, b) + .05) / (Math.min(a, b) + .05), `contrast: ${p.text}`).toBeGreaterThanOrEqual(4.5);
  }
}
async function screenshot(page: Page, name: string) {
  await mkdir('../data/task58-3/screenshots', { recursive: true });
  await page.screenshot({ path: `../data/task58-3/screenshots/${name}.png`, fullPage: true });
}

for (const width of [1920, 1280, 390]) {
  test(`light console is readable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1080 }); await backend(page); await page.goto('/control-center/');
    await expect(page.getByTestId('document-total')).toHaveText('2');
    const surface = await page.locator('.operations-wall').evaluate(el => ({ bg: getComputedStyle(el).backgroundColor, image: getComputedStyle(el).backgroundImage }));
    expect(luminance(surface.bg)).toBeGreaterThan(.85);
    expect(surface.image).toBe('none');
    await readable(page.locator('.wall-title p, .wall-intro p:not(.wall-overline), .wall-metrics article>span, .wall-portal p, .wall-legend span'), 14);
    await readable(page.locator('.wall-metrics p, .wall-footnote, .wall-subtle, .record-row small, .record-row time, .wall-source>span:last-child, .wall-roadmap small, .wall-footer>span'), 12);
    await expect(page.getByRole('link', { name: '进入 Bio-Agent', exact: true })).toHaveAttribute('href', '/agent/');
    await expect(page.getByRole('link', { name: '进入知识库', exact: true })).toHaveAttribute('href', '/knowledge/');
    const tab = page.getByRole('tab', { name: '任务监控' }); await tab.focus();
    expect(await tab.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none');
    await page.getByRole('heading', { name: '科研智能管理中台', exact: true }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await screenshot(page, `overview-${width}`);
    await page.locator('.wall-footer').scrollIntoViewIfNeeded();
    await screenshot(page, `overview-lower-${width}`);
  });

  test(`detail lists use available space at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1080 }); await backend(page); await page.goto('/control-center/');
    await page.getByRole('tab', { name: '任务监控' }).click();
    const list = page.getByRole('list', { name: '任务列表' }); await expect(list).toBeVisible();
    const [listBox, bodyBox] = await Promise.all([list.boundingBox(), page.locator('.control-body').boundingBox()]);
    expect(listBox!.width / bodyBox!.width).toBeGreaterThan(.95);
    await readable(page.locator('.control-tasks li>div, .control-tasks button, .control-filters label'), 14);
    await readable(page.locator('.control-tasks small, .control-caption'), 12);
    await page.getByRole('button', { name: `查看任务 ${nativeId}` }).scrollIntoViewIfNeeded();
    await screenshot(page, `tasks-${width}`);
    await page.getByRole('button', { name: `查看任务 ${nativeId}` }).click();
    await expect(page.getByRole('complementary', { name: '任务详情' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.getByRole('tab', { name: '知识运营' }).click();
    const docs = page.getByRole('list', { name: '运营资料列表' }); await expect(docs).toBeVisible();
    const [docsBox, docsBody] = await Promise.all([docs.boundingBox(), page.locator('.knowledge-operation-body').boundingBox()]);
    expect(docsBox!.width / docsBody!.width).toBeGreaterThan(.95);
    await readable(page.locator('.knowledge-operation-body li button, .knowledge-status'), 14);
    await readable(page.locator('.knowledge-operation-body small'), 12);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await docs.getByText('READY 记录', { exact: true }).scrollIntoViewIfNeeded();
    await screenshot(page, `knowledge-${width}`);
  });
}
