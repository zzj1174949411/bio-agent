import { expect, test } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import type { AssessmentRun } from '../src/api/knowledgeAssessment';

const doc = { id: 'paper', base_id: 'library', filename: 'Control fixture.pdf', status: 'READY' };
const ref = {
  schema_version: 'local-evidence.v2', chunk_id: 'chunk', document_id: 'paper', base_id: 'library',
  page: 1, parse_revision: 'parse-1', index_revision: 'index-1', element_id: 'text',
  content_sha256: '0'.repeat(64),
};
const questions = {
  id: 'dataset', name: '参考题集', version: 2, digest: 'synthetic', questions: 1,
};
const timestamp = '2026-11-23T08:00:00Z';
const completed: AssessmentRun = {
  id: 'assessment', status: 'COMPLETED', error_code: null, created_at: timestamp, updated_at: timestamp,
  options: { mode: 'import', base_id: 'library' }, base_name: '质控实验', stages: {
    PARSING: timestamp, INDEXING: timestamp, EVALUATING: timestamp,
  }, submitted: 1, dataset: questions, reserved: { calls: 2, input_bytes: 2500, output_tokens: 400 },
  documents: { paper: { filename: doc.filename, reused: false, status: 'READY',
    parse_seconds: 1, index_seconds: 2 } },
  sources: { paper: { page_count: 1, chunks: 5, parser_version: 'fixture', chunking_algorithm: 'structured-v2' } },
  questions: { q1: {
    reference: { id: 'q1', question: '质控温度是多少？', reference_answer: '20 °C',
      reference_claims: ['质控温度为 20 °C'], answerable: true },
    status: 'COMPLETED', metrics: [1, 1], ranked: [ref], context_refs: [ref],
    context: { evidence: [{ chunk_id: 'chunk', text: 'Control was kept at 20 °C.', context: '' }] },
    phases: {
      generate: { status: 'COMPLETED', answer: '质控温度为 20 °C。', citations: [ref] },
      judge: { status: 'COMPLETED', judgment: {
        correctness: 'partial', faithfulness: 'correct', covered_claims: [1],
        supported_citations: ['chunk'], unsupported_claims: [], numbers_and_units: 'correct',
        abstention: null, reason: '数值和单位有证据支持。',
      } },
    },
  } },
};

for (const width of [1280, 390]) {
  test(`import, resume after refresh and inspect references at ${width}px`, async ({page}) => {
    await page.setViewportSize({ width, height: 900 });
    let submits = 0;
    let reads = 0;
    let validations = 0;
    await page.route('**/api/v1/**', async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const path = url.pathname.replace('/api/v1', '');
      const reply = (json: unknown, status = 200) => route.fulfill({json, status});
      switch (path) {
        case '/workbench/bootstrap': return reply({csrf_token: 'assessment-mock'});
        case '/knowledge/bases': return reply({items: [{id: 'library', name: '质控实验'}]});
        case '/knowledge/bases/library/documents': return reply({items: [doc]});
        case '/knowledge/assessment-datasets':
          return request.method() === 'POST' ? reply(questions, 201) : reply({items: []});
        case '/knowledge/assessment-models': return reply({items: [{
          id: 'fixture', label: '评测模型', model: 'fixture-v1', supported: true,
        }]});
        case '/knowledge/assessments':
          if (request.method() === 'POST') {
            submits++;
            expect(request.headers()['x-csrf-token']).toBe('assessment-mock');
            expect(request.postData()).toContain('Control fixture.pdf');
            return reply({...completed, status: 'PARSING', questions: {}, sources: null}, 202);
          }
          return reply({items: submits ? [completed] : []});
        case '/knowledge/assessments/assessment':
          reads++;
          return reply(reads < 2 ? {...completed, status: 'INDEXING', questions: {}, sources: null} : completed);
        case '/knowledge/evidence/validate':
          validations++;
          expect(request.postDataJSON()).toMatchObject({chunk_id: 'chunk', index_revision: 'index-1'});
          return reply({detail: {code: 'EVIDENCE_STALE'}}, 409);
        default: return reply({items: []});
      }
    });

    await page.goto('/knowledge/');
    await expect(page.getByRole('heading', {name: '导入并评测'})).toBeVisible();
    await expect(page.getByText(/本场仅检索/)).toBeVisible();
    await page.getByLabel('PDF 文件').setInputFiles({name: doc.filename, mimeType: 'application/pdf', buffer: Buffer.from('%PDF-mock')});
    await page.getByLabel('导入题集 JSON').setInputFiles({name: 'reference.json', mimeType: 'application/json', buffer: Buffer.from('{}')});
    await page.getByLabel('生成模型').selectOption('fixture');
    await page.getByLabel('评审模型').selectOption('fixture');
    await expect(page.getByText(/本场将自动生成答复并评分/)).toBeVisible();
    await page.locator('button[type=submit]').filter({hasText: '导入并评测'}).press('Enter');
    await expect(page).toHaveURL(/run=assessment/);
    await page.reload();
    await expect(page.getByRole('button', {name: '查看逐题报告'})).toBeVisible();
    expect(submits).toBe(1);
    const screenshots = resolve('../data/task75/ui');
    mkdirSync(screenshots, {recursive: true});
    await page.screenshot({path: resolve(screenshots, `workspace-${width}.png`)});
    await page.getByRole('button', {name: '查看逐题报告'}).click();
    await expect(page.getByText('50.0%', {exact: false})).toBeVisible();
    await page.getByText('质控温度是多少？ · 完成').click();
    await expect(page.getByText('数值和单位有证据支持。')).toBeVisible();
    await expect(page.getByText('Control was kept at 20 °C.')).toBeVisible();
    await page.getByRole('button', {name: 'Control fixture.pdf · 第 1 页'}).first().click();
    await expect(page.getByText(/已撤销或不可验证/)).toBeVisible();
    expect(validations).toBe(1);
    expect(await page.evaluate(() => {
      const scroller = document.querySelector('.knowledge-portal-content')!;
      return scroller.scrollWidth <= scroller.clientWidth;
    })).toBeTruthy();
    await page.screenshot({path: resolve(screenshots, `report-${width}.png`)});
  });
}
