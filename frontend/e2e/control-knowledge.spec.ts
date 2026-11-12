import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

for(const width of [1280,390]) test(`knowledge operations versions, paging and offline ${width}px`,async({page})=>{
  await page.setViewportSize({width,height:1000});
  const id='b8b439c9-c576-4f87-ae41-69e0810c38c9';
  const base='a8b439c9-c576-4f87-ae41-69e0810c38c9';
  const filename='<img onerror=alert(1)>.pdf';
  let offline=false,seenFailureFilter=false;
  await page.route('**/api/v1/**',async route=>{
    const url=new URL(route.request().url()),path=url.pathname;
    if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
    if(path.endsWith('/control-center/snapshot'))return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',sources:[],tasks:[],counts:{}}});
    if(path.endsWith('/control-center/snapshot'))return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',sources:[],tasks:[],counts:{}}});
    if(path.endsWith('/control-center/knowledge')){
      if(offline)return route.fulfill({status:503,json:{detail:{code:'KNOWLEDGE_MONITOR_UNAVAILABLE'}}});
      if(url.searchParams.get('failed_only')==='true')seenFailureFilter=true;
      const offset=Number(url.searchParams.get('offset')??0);
      return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',bases:[{id:base,name:'文献库',total:30,status_counts:{READY:30}}],bases_truncated:false,scope_total:30,status_counts:{READY:30},filtered_total:30,limit:25,offset,items:[{
        id,base_id:base,filename:offset?'第二页.pdf':filename,source_sha256:'a'.repeat(64),created_at:'2026-11-12T00:00:00Z',status:'READY',
        current_revision:id,published_revision:id,parser_version:'fixture-parser-v1',parse_job_id:id,parse_status:'PARSED',parse_stage:'parsed',parse_error:null,
        index_revision:id,index_model:'fixture:embedding-v1',index_dimension:3,index_record_matches:true,
        index_job:{id,status:'FAILED',error_code:'INDEX_INTERRUPTED',model_identity:'fixture:embedding-v1',updated_at:'2026-11-12T00:00:00Z'},issues:[],
      }]}});
    }
    return route.fulfill({json:{items:[]}});
  });
  await page.goto('/control-center/');
  await page.getByRole('tab',{name:'知识运营',exact:true}).click();
  await page.getByRole('button',{name:`查看资料 ${filename}`,exact:true}).click();
  await expect(page.getByLabel('资料版本详情')).toContainText('fixture-parser-v1');
  await expect(page.getByLabel('资料版本详情')).toContainText('INDEX_INTERRUPTED');
  await expect(page.getByRole('link',{name:'打开原始 PDF'})).toHaveAttribute('href',`/api/v1/knowledge/documents/${id}/pdf`);
  expect(await page.locator('.knowledge-operations img,.knowledge-operations script').count()).toBe(0);
  await page.getByRole('button',{name:'下一页资料'}).click();
  await expect(page.getByRole('button',{name:'查看资料 第二页.pdf',exact:true})).toBeVisible();
  await page.getByLabel('仅失败记录').check();
  await expect.poll(()=>seenFailureFilter).toBe(true);
  await page.getByLabel('资料所属库').selectOption(base);
  await page.getByRole('button',{name:`查看资料 ${filename}`,exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await mkdir('../data/task58/screenshots',{recursive:true});
  await page.getByLabel('科研管理中台',{exact:true}).evaluate(element=>{element.scrollTop=0;});
  await page.screenshot({path:`../data/task58/screenshots/knowledge-${width}.png`,fullPage:true});
  await page.getByLabel('资料版本详情').scrollIntoViewIfNeeded();
  await page.screenshot({path:`../data/task58/screenshots/knowledge-detail-${width}.png`,fullPage:true});
  offline=true;
  await page.getByRole('button',{name:'刷新知识库'}).click();
  await expect(page.getByRole('alert')).toHaveText('连接中断，以下为历史快照；资料详情已关闭。');
  await expect(page.getByRole('link',{name:'打开原始 PDF'})).toHaveCount(0);
  await expect(page.getByRole('button',{name:`查看资料 ${filename}`,exact:true})).toBeDisabled();
});
