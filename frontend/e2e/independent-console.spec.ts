import {test,expect,type Page} from '@playwright/test';
import {mkdir} from 'node:fs/promises';

const base='a8b439c9-c576-4f87-ae41-69e0810c38c9';
async function backend(page:Page){
  const calls:string[]=[];let offline=false;
  await page.route('**/api/v1/**',async route=>{
    const url=new URL(route.request().url()),path=url.pathname;calls.push(path);
    if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
    if(path.endsWith('/control-center/snapshot')){
      if(offline)return route.fulfill({status:503,json:{detail:{code:'OFFLINE'}}});
      return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',sources:[{id:'bioagent',label:'Bio-Agent 分析',availability:'AVAILABLE',observed_at:'2026-11-12T00:00:00Z',issue_count:0,truncated:false},{id:'rag',label:'RAG 文献处理',availability:'AVAILABLE',observed_at:'2026-11-12T00:00:00Z',issue_count:0,truncated:false}],counts:{RUNNING:2,WAITING:1,SUCCEEDED:6,QUEUED:2,FAILED:1,UNKNOWN:0,CANCELLED:0,PREPARING:0},tasks:[
        {id:'bioagent:run-1',native_id:'run-1',source_id:'bioagent',kind:'analysis',status:'RUNNING',raw_status:'RUNNING',stage:'RUNNING',updated_at:'2026-11-12T00:03:00Z',started_at:null,qc_status:null,evidence_status:'INDEX_ONLY'},
        {id:'bioagent:run-2',native_id:'run-2',source_id:'bioagent',kind:'analysis',status:'WAITING',raw_status:'AWAITING_APPROVAL',stage:'AWAITING_APPROVAL',updated_at:'2026-11-12T00:02:00Z',started_at:null,qc_status:null,evidence_status:'INDEX_ONLY'},
        {id:'rag:job-3',native_id:'job-3',source_id:'rag',kind:'document',status:'RUNNING',raw_status:'PARSING',stage:'PARSING',updated_at:'2026-11-12T00:01:00Z',started_at:null,qc_status:null,evidence_status:'SOURCE_RECORD'},
        ...['SUCCEEDED','SUCCEEDED','SUCCEEDED','SUCCEEDED','SUCCEEDED','SUCCEEDED','QUEUED','QUEUED','FAILED'].map((status,i)=>({id:`bioagent:history-${i}`,native_id:`history-${i}`,source_id:'bioagent',kind:'analysis',status,raw_status:status==='SUCCEEDED'?'COMPLETED':status,stage:status==='SUCCEEDED'?'COMPLETED':status,updated_at:'2026-11-11T23:00:00Z',started_at:null,qc_status:null,evidence_status:status==='SUCCEEDED'?'VERIFIED':'INDEX_ONLY'})),
      ]}});
    }
    if(path.endsWith('/control-center/knowledge'))return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',bases:[{id:base,name:'神经科学文献',total:68,status_counts:{READY:48,PARSED:12,INDEXING:5,FAILED:3}}],bases_truncated:false,scope_total:68,status_counts:{READY:48,PARSED:12,INDEXING:5,FAILED:3},items:[],filtered_total:68,offset:0,limit:5}});
    if(path.endsWith('/readiness'))return route.fulfill({json:{ready:false,code:'KNOWLEDGE_MODELS_MISSING'}});
    if(path.endsWith('/limits'))return route.fulfill({json:{max_pdf_bytes:52428800,max_files_per_request:4,max_files_per_selection:100,max_request_bytes:210763776}});
    return route.fulfill({json:{items:[]}});
  });
  return {calls,disconnect:()=>{offline=true;}};
}
for(const width of [1920,1280,390])test(`independent digital wall ${width}px`,async({page})=>{
  await page.setViewportSize({width,height:1080});const state=await backend(page);
  await page.goto('/control-center/');
  await expect(page.getByRole('heading',{name:'科研智能管理中台'})).toBeVisible();
  await expect(page.getByTestId('document-total')).toHaveText('68');
  await expect(page.getByTestId('analysis-running')).toHaveText('1');
  await expect(page.locator('.sidebar')).toHaveCount(0);
  expect(state.calls.some(path=>/workbench|model-profiles/.test(path))).toBe(false);
  await expect(page.getByRole('img',{name:'资料状态分布环形图'})).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await mkdir('../data/task58-1/screenshots',{recursive:true});
  await page.screenshot({path:`../data/task58-1/screenshots/console-${width}.png`,fullPage:true});
  state.disconnect();await page.getByRole('button',{name:'刷新大屏'}).click();
  await expect(page.getByRole('alert')).toContainText('历史快照');
  await expect(page.getByTestId('document-total')).toHaveText('68');
});
test('three applications have distinct URLs and return navigation',async({page,context})=>{
  await backend(page);await page.goto('/');
  await page.getByRole('link',{name:'进入 Bio-Agent',exact:true}).click();
  await expect(page).toHaveURL(/\/agent\/$/);
  await expect(page.getByRole('heading',{name:'今天想研究什么？'})).toBeVisible();
  await page.reload();await expect(page.locator('.sidebar')).toBeVisible();
  const [consolePage]=await Promise.all([context.waitForEvent('page'),page.getByRole('link',{name:'管理中台',exact:true}).click()]);
  await consolePage.waitForLoadState();await expect(consolePage).toHaveURL(/\/control-center\/$/);await consolePage.close();
  await page.goto('/knowledge/');
  await expect(page.getByRole('heading',{name:'知识库管理',exact:true})).toBeVisible();
  await expect(page.locator('.sidebar')).toHaveCount(0);
  await expect(page.getByRole('link',{name:'返回管理中台',exact:true})).toHaveAttribute('href','/control-center/');
  await page.reload();await expect(page.getByRole('heading',{name:'知识库管理',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'返回管理中台',exact:true}).click();
  await expect(page).toHaveURL(/\/control-center\/$/);
  await expect(page.getByRole('heading',{name:'科研智能管理中台'})).toBeVisible();
});
