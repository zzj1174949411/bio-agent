import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

for (const width of [1280, 390]) test(`control center sources, filtering and offline snapshot ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 1000 });
  const identity = 'b8b439c9-c576-4f87-ae41-69e0810c38c9';
  let offline = false;
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/bootstrap')) return route.fulfill({ json: { csrf_token: 'fixture' } });
    if (path.endsWith('/control-center/knowledge')) return route.fulfill({json:{observed_at:'2026-11-12T08:00:00Z',bases:[],bases_truncated:false,scope_total:0,status_counts:{},items:[],filtered_total:0,offset:0,limit:5}});
    if (path.endsWith('/control-center/snapshot')) {
      if (offline) return route.fulfill({ status: 503, json: { detail: { code: 'UNAVAILABLE' } } });
      return route.fulfill({ json: {
        observed_at: '2026-11-12T08:00:00Z',
        sources: [
          { id: 'bioagent', label: 'Bio-Agent 分析', availability: 'AVAILABLE', observed_at: '2026-11-12T08:00:00Z', truncated: false, issue_count: 0, error_code: null },
          { id: 'rag', label: 'RAG 文献处理', availability: 'DEGRADED', observed_at: '2026-11-12T08:00:00Z', truncated: false, issue_count: 1, error_code: null },
          { id: 'research', label: 'Bio-Agent 分析流程', availability: 'AVAILABLE', observed_at: '2026-11-12T08:00:00Z', truncated: false, issue_count: 0, error_code: null },
          { id: 'workflow', label: 'Bio-Agent 多步骤工作流', availability: 'AVAILABLE', observed_at: '2026-11-12T08:00:00Z', truncated: false, issue_count: 0, error_code: null },
        ],
        tasks: [
          { id: `bioagent:${identity}`, native_id: identity, source_id: 'bioagent', kind: 'analysis', raw_status: 'AWAITING_APPROVAL', status: 'WAITING', stage: 'AWAITING_APPROVAL', updated_at: '2026-11-12T07:00:00Z', started_at: null, qc_status: 'WARN', evidence_status: 'INDEX_ONLY' },
          { id: 'rag:paper', native_id: 'paper', source_id: 'rag', kind: 'document', raw_status: 'PARSED', status: 'WAITING', stage: 'PARSED', updated_at: '2026-11-12T06:00:00Z', started_at: null, qc_status: null, evidence_status: 'SOURCE_RECORD' },
          { id: 'research:reproduction', native_id: 'reproduction', source_id: 'research', kind: 'research', raw_status: 'COMPLETED', status: 'SUCCEEDED', stage: 'paper / COMPLETED', updated_at: '2026-11-12T09:00:00Z', started_at: null, qc_status: null, evidence_status: 'SOURCE_RECORD' },
          { id: 'workflow:workflow', native_id: 'workflow', source_id: 'workflow', kind: 'workflow', raw_status: 'AWAITING_APPROVAL', status: 'WAITING', stage: 'AWAITING_APPROVAL', updated_at: '2026-11-12T08:00:00Z', started_at: null, qc_status: null, evidence_status: 'SOURCE_RECORD' },
        ], counts: { PREPARING: 0, QUEUED: 0, WAITING: 3, RUNNING: 0, SUCCEEDED: 1, FAILED: 0, CANCELLED: 0, UNKNOWN: 0 },
      } });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto('/control-center/');
  await expect(page.getByRole('heading', { name: '科研智能管理中台' })).toBeVisible();
  await page.getByRole('tab',{name:'任务监控',exact:true}).click();
  await page.getByRole('button', { name: `查看任务 ${identity}` }).click();
  await expect(page.getByLabel('任务详情')).toContainText('WARN');
  await page.getByLabel('任务来源', { exact: true }).selectOption('rag');
  await expect(page.getByLabel('任务列表')).toContainText('paper');
  await expect(page.getByLabel('任务列表')).not.toContainText(identity);
  await page.getByLabel('任务来源', { exact: true }).selectOption('research');
  await expect(page.getByLabel('任务列表')).toContainText('Bio-Agent 分析流程');
  await page.getByRole('button', { name: '查看任务 reproduction', exact: true }).click();
  await expect(page.getByLabel('任务详情')).toContainText('paper / COMPLETED');
  await expect(page.getByLabel('任务详情')).toContainText('来源持久化状态记录');
  await page.getByLabel('任务来源', { exact: true }).selectOption('workflow');
  await expect(page.getByLabel('任务列表')).toContainText('Bio-Agent 多步骤工作流');
  await expect(page.getByLabel('任务列表')).not.toContainText('reproduction');
  await page.getByLabel('任务来源', { exact: true }).selectOption('');
  await page.getByRole('button', { name: `查看任务 ${identity}` }).click();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await mkdir('../data/task57/screenshots', { recursive: true });
  await page.getByLabel('科研管理中台', { exact: true }).evaluate(element => { element.scrollTop = 0; });
  await page.screenshot({ path: `../data/task57/screenshots/control-${width}.png`, fullPage: true });
  offline = true;
  await page.getByRole('button', { name: '刷新任务' }).click();
  await expect(page.getByRole('alert')).toHaveText('连接中断，以下为历史快照。');
  await expect(page.getByRole('button', { name: `查看任务 ${identity}` })).toBeVisible();
});

for (const width of [1280, 390]) test(`named task steps update with real snapshot fields ${width}px`, async ({ page }) => {
  await page.setViewportSize({width,height:1000});
  let current = 1;
  const stamp = '2026-11-23T07:00:00Z';
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/control-center/snapshot')) {
      return route.fulfill({json:{observed_at:stamp,
        sources:[{id:'research',label:'Bio-Agent 分析流程',availability:'AVAILABLE',observed_at:stamp,issue_count:0,truncated:false,error_code:null}],
        tasks:[{id:'research:fixture',native_id:'fixture',source_id:'research',kind:'research',
          title:'GSE63310 · Law v2 全图复现',project_title:'论文方法验证',conversation_title:'GSE63310',
          status:'RUNNING',raw_status:'RUNNING',stage:current===1?'低表达过滤':'limma-voom 拟合',
          updated_at:stamp,started_at:null,qc_status:null,evidence_status:'SOURCE_RECORD',
          progress:{updated_at:stamp,completed_steps:current,total_steps:3,steps:
            ['读取原始计数','低表达过滤','limma-voom 拟合'].map((title,index)=>({id:`s${index}`,title,
              state:index<current?'COMPLETED':index===current?'RUNNING':'PENDING',
              started_at:index<=current?stamp:null,finished_at:index<current?stamp:null}))},
        }],counts:{PREPARING:0,WAITING:0,QUEUED:0,RUNNING:1,SUCCEEDED:0,FAILED:0,CANCELLED:0,UNKNOWN:0}}});
    }
    if (url.pathname.endsWith('/control-center/knowledge')) return route.fulfill({json:{observed_at:stamp,bases:[],scope_total:0,status_counts:{},items:[],filtered_total:0,bases_truncated:false,limit:5,offset:0}});
    return route.fulfill({json:{items:[]}});
  });
  await page.goto('/control-center/');
  await expect(page.locator('.wall-recent')).toContainText('GSE63310 · Law v2 全图复现');
  await page.getByRole('tab',{name:'任务监控',exact:true}).click();
  const list = page.getByLabel('任务列表');
  await expect(list).toContainText('论文方法验证 / GSE63310');
  await expect(list).toContainText('低表达过滤');
  await expect(list).toContainText('已完成 1 / 3 步');
  await page.getByRole('button',{name:'查看任务 GSE63310 · Law v2 全图复现',exact:true}).click();
  await expect(page.getByLabel('分步执行记录')).toContainText('尚未开始');
  current=2;
  await page.getByRole('button',{name:'刷新任务',exact:true}).click();
  await expect(list).toContainText('已完成 2 / 3 步');
  await expect(list.locator('.control-task-stage')).toContainText('limma-voom 拟合');
  await expect(page.getByLabel('分步执行记录').locator('[data-step-state="RUNNING"]')).toContainText('limma-voom 拟合');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
});
