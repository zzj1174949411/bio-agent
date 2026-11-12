import { test, expect, type BrowserContext } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// HTTP Mock tests UI continuity only; real cookie/SQLite/lineage is verified by TestClient.
for (const width of [1280, 390]) test(`workspace across two browsers and cleared cookies ${width}px`, async ({browser}) => {
  const messages = [{id:'old',role:'user',content:'已有的研究记录',created_at:'2026-11-12'}];
  let submissions = 0; let offline = false;
  const chat = {id:'c',project_id:'p',title:'旧研究聊天',archived:false,selected_profile_id:'model'};
  const contexts: BrowserContext[] = [];
  async function open() {
    const context = await browser.newContext({viewport:{width,height:900}}); contexts.push(context);
    await context.addInitScript(() => localStorage.setItem('bioagent.workbench.chat',JSON.stringify({project:'p',chat:'c'})));
    await context.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if(path.endsWith('/owner-session'))return route.fulfill({status:204,headers:{'set-cookie':'bioagent_workbench_owner=fixture; Path=/; HttpOnly; SameSite=Strict'}});
      if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
      if(path.endsWith('/projects'))return route.fulfill({json:{items:[{id:'p',title:'本机项目',archived:false}]}});
      if(path.endsWith('/conversations'))return route.fulfill({json:{items:[chat]}});
      if(path.endsWith('/model-profiles'))return route.fulfill({json:{items:[{id:'model',label:'Mock',model:'mock',provider:'ollama'}]}});
      if(path.endsWith('/messages'))return route.fulfill({json:{items:messages}});
      if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:''});
      if(path.endsWith('/evidence-selection'))return route.fulfill({json:{...chat,selected_evidence_bundle_ids:["bundle"]}});
      if(path.endsWith('/evidence-bundles/bundle'))return route.fulfill({json:{id:'bundle',items:[{reference:{document_id:'doc',page:1,chunk_id:'chunk'},quote:'可核验的旧文献证据'}]}});
      if(path.endsWith('/matrices'))return route.fulfill({json:null});
      if(path.endsWith('/turns') && route.request().method()==='POST') {
        if(offline)return route.abort('failed');
        submissions++;
        messages.push({id:`m${submissions}`,role:'user',content:route.request().postDataJSON().text,created_at:'2026-11-12'});
        return route.fulfill({status:202,json:{id:`t${submissions}`,status:'COMPLETED',input_revision:0,pending_input:null,run_id:null}});
      }
      return route.fulfill({json:{items:[]}});
    });
    const page = await context.newPage(); await page.goto('/agent/');
    await expect(page.getByText('已有的研究记录',{exact:true})).toBeVisible();
    await expect(page.getByLabel('研究证据选择')).toBeVisible();
    await expect(page.getByRole('link',{name:'查看访问恢复步骤'})).toHaveCount(0);
    return page;
  }
  try {
    const first = await open(); const second = await open();
    await contexts[1].clearCookies(); await second.reload();
    await expect(second.getByText('已有的研究记录',{exact:true})).toBeVisible();
    await second.getByLabel('消息',{exact:true}).fill('新浏览器继续研究');
    await second.getByRole('button',{name:'发送',exact:true}).click();
    await expect.poll(()=>submissions).toBe(1);
    await first.reload(); await expect(first.getByText('新浏览器继续研究',{exact:true})).toBeVisible();
    offline=true;
    await first.getByLabel('消息',{exact:true}).fill('连接失败保留草稿');
    await first.getByRole('button',{name:'发送',exact:true}).click();
    await expect(first.getByRole('alert')).toContainText('请检查连接');
    await expect(first.getByLabel('消息',{exact:true})).toHaveValue('连接失败保留草稿');
    expect(await first.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    await mkdir('../data/task56/workspace-access/screenshots',{recursive:true});
    await first.screenshot({path:`../data/task56/workspace-access/screenshots/workspace-${width}.png`,fullPage:true});
  } finally {for(const context of contexts)await context.close();}
});
