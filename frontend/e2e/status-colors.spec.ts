import { test, expect, type Locator, type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// FAILED intentionally comes first: a positional palette must not paint it green.
const taskStates = ['FAILED', 'SUCCEEDED', 'RUNNING', 'WAITING', 'UNKNOWN', 'QUEUED', 'PREPARING', 'CANCELLED'];
const documentStates = ['FAILED', 'READY', 'PARSING', 'INDEXING', 'PARSED', 'UNKNOWN', 'QUEUED', 'CANCELLED'];
const observed = '2026-11-12T00:00:00Z';
async function backend(page: Page) {
  let reduced = false;
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/control-center/snapshot')) return route.fulfill({ json: {
      observed_at: observed, sources: [{ id: 'rag', label: 'RAG 文献处理', availability: 'AVAILABLE', observed_at: observed, issue_count: 0, truncated: false }],
      counts: Object.fromEntries((reduced ? ['SUCCEEDED', 'FAILED'] : taskStates).map(status => [status, 1])),
      tasks: (reduced ? ['SUCCEEDED', 'FAILED'] : taskStates).map(status => ({ id: `rag:${status}`, native_id: `task-${status}`, source_id: 'rag', kind: 'document', status, raw_status: status, stage: status, updated_at: observed, started_at: null, qc_status: null, evidence_status: 'SOURCE_RECORD' })),
    } });
    if (path.endsWith('/control-center/knowledge')) return route.fulfill({ json: {
      observed_at: observed, bases: [], bases_truncated: false, scope_total: 8,
      status_counts: Object.fromEntries((reduced ? ['READY', 'FAILED'] : documentStates).map(status => [status, reduced ? 4 : 1])),
      filtered_total: 8, offset: 0, limit: 25,
      items: documentStates.map(status => ({ id: `document-${status}`, base_id: 'fixture', filename: `${status}.pdf`, source_sha256: 'a'.repeat(64), created_at: observed, status, current_revision: '1', published_revision: null, parser_version: null, parse_job_id: null, parse_status: status, parse_stage: status, parse_error: null, index_revision: null, index_model: null, index_dimension: null, index_record_matches: false, index_job: null, issues: [] })),
    } });
    return route.fulfill({ json: { items: [] } });
  });
  return () => { reduced = true; };
}

const rgb = (color: string) => color.match(/[\d.]+/g)!.slice(0, 3).map(Number);
async function badge(locator: Locator, tone: 'red' | 'green' | 'blue' | 'amber' | 'gray' | 'purple') {
  await expect(locator).toBeVisible();
  const paint = await locator.evaluate(el => { const s = getComputedStyle(el); return { color: s.color, background: s.backgroundColor }; });
  const [r, g, b] = rgb(paint.color);
  if (tone === 'red') expect(r).toBeGreaterThan(g * 1.3);
  if (tone === 'green') expect(g).toBeGreaterThan(r * 1.2);
  if (tone === 'blue') expect(b).toBeGreaterThan(r * 1.2);
  if (tone === 'amber') { expect(r).toBeGreaterThan(b * 1.2); expect(g).toBeGreaterThan(b); }
  if (tone === 'purple') { expect(b).toBeGreaterThan(g); expect(r).toBeGreaterThan(g); }
  if (tone === 'gray') expect(Math.max(r, g, b) - Math.min(r, g, b)).toBeLessThan(40);
  const luminance = (color: string) => rgb(color).map(c => c / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4).reduce((s, c, i) => s + c * [.2126, .7152, .0722][i], 0);
  const l1 = luminance(paint.color), l2 = luminance(paint.background);
  expect((Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05)).toBeGreaterThanOrEqual(4.5);
  return paint;
}
const fill = (locator: Locator) => locator.evaluate(el => getComputedStyle(el).backgroundColor);

for (const width of [1280, 390]) {
  test(`task statuses have distinct readable colors at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1080 }); await backend(page); await page.goto('/control-center/');
    await page.getByRole('tab', { name: '任务监控' }).click();
    const list = page.getByRole('list', { name: '任务列表' });
    const failed = await badge(list.getByText('失败', { exact: true }), 'red');
    const succeeded = await badge(list.getByText('已完成', { exact: true }), 'green');
    expect(failed.background).not.toBe(succeeded.background);
    await badge(list.getByText('来源记录运行中', { exact: true }), 'blue');
    await badge(list.getByText('等待处理', { exact: true }), 'amber');
    await badge(list.getByText('待核验', { exact: true }), 'amber');
    await badge(list.getByText('排队中', { exact: true }), 'purple');
    await badge(list.getByText('准备中', { exact: true }), 'purple');
    await badge(list.getByText('已取消', { exact: true }), 'gray');
    await expect(page.getByRole('combobox', { name: '任务状态' })).toBeVisible();
    await page.getByRole('combobox', { name: '任务状态' }).selectOption('FAILED');
    await badge(list.getByText('失败', { exact: true }), 'red');
    await expect(list.getByText('已完成', { exact: true })).toHaveCount(0);
    await page.getByRole('combobox', { name: '任务状态' }).selectOption('');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await mkdir('../data/task58-2/screenshots', { recursive: true });
    await list.getByText('已完成', { exact: true }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: `../data/task58-2/screenshots/tasks-${width}.png`, fullPage: true });
  });

  test(`charts preserve status meaning after reordering at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1080 }); const reduce = await backend(page); await page.goto('/control-center/');
    const recent = page.locator('.wall-recent');
    await badge(recent.getByText('失败', { exact: true }), 'red');
    await badge(recent.getByText('已完成', { exact: true }), 'green');
    await badge(recent.getByText('运行记录', { exact: true }), 'blue');
    await badge(recent.getByText('等待处理', { exact: true }), 'amber');
    await badge(recent.getByText('待核验', { exact: true }), 'amber');
    const bar = (name: string) => page.locator('.wall-bars>div').filter({ has: page.getByText(name, { exact: true }) }).locator('i');
    const legend = (name: string) => page.locator('.wall-legend li').filter({ has: page.getByText(name, { exact: true }) }).locator('i');
    const failed = await fill(bar('失败')), succeeded = await fill(bar('已完成'));
    expect(rgb(failed)[0]).toBeGreaterThan(rgb(failed)[1] * 1.2);
    expect(rgb(succeeded)[1]).toBeGreaterThan(rgb(succeeded)[0] * 1.2);
    expect(await fill(legend('失败'))).toBe(failed);
    expect(await fill(legend('READY'))).toBe(succeeded);
    expect(await page.locator('.wall-donut circle').nth(1).evaluate(el => getComputedStyle(el).stroke)).toBe(failed);
    reduce(); await page.getByRole('button', { name: '刷新大屏' }).click();
    await expect(page.locator('.wall-legend li')).toHaveCount(2);
    expect(await fill(bar('失败'))).toBe(failed);
    expect(await fill(bar('已完成'))).toBe(succeeded);
    expect(await fill(legend('失败'))).toBe(failed);
    expect(await page.locator('.wall-donut circle').nth(2).evaluate(el => getComputedStyle(el).stroke)).toBe(failed);
  });

  test(`knowledge statuses share task colors at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1080 }); await backend(page); await page.goto('/control-center/');
    await page.getByRole('tab', { name: '知识运营' }).click();
    const list = page.getByRole('list', { name: '运营资料列表' });
    await badge(list.getByText('失败', { exact: true }), 'red');
    await badge(list.getByText('READY 记录', { exact: true }), 'green');
    await badge(list.getByText('解析中', { exact: true }), 'blue');
    await badge(list.getByText('索引中', { exact: true }), 'blue');
    await badge(list.getByText('已解析，等待索引', { exact: true }), 'amber');
    await badge(list.getByText('待核验', { exact: true }), 'amber');
    await badge(list.getByText('排队中', { exact: true }), 'purple');
    await badge(list.getByText('已取消', { exact: true }), 'gray');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}
