import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

// HTTP fixtures exercise UI ordering/errors; real Set-Cookie/SQLite are tested by TestClient.
for (const width of [1280, 390]) test(`owner initialization, conflict recovery and draft ${width}px`, async ({page}) => {
  await page.setViewportSize({width, height:900});
  let initialized = false; let initializations = 0; let blockedReads = 0; let networkFailure = false;
  const chat = {id:'c', project_id:'p', title:'旧研究聊天', archived:false, selected_profile_id:'model'};
  await page.addInitScript(() => localStorage.setItem('bioagent.workbench.chat', JSON.stringify({project:'p',chat:'c'})));
  await page.route('**/api/v1/**', async route => {
    const request = route.request(); const path = new URL(request.url()).pathname;
    if (path.endsWith('/owner-session')) {
      initializations++;
      await new Promise(resolve => setTimeout(resolve, 100));
      initialized = true;
      return route.fulfill({status:204});
    }
    if (path.endsWith('/bootstrap')) return route.fulfill({json:{csrf_token:'fixture'}});
    if (path.endsWith('/projects')) return route.fulfill({json:{items:[{id:'p',title:'本地项目',archived:false}]}});
    if (path.endsWith('/conversations')) return route.fulfill({json:{items:[chat]}});
    if (path.endsWith('/model-profiles')) return route.fulfill({json:{items:[{id:'model',label:'Mock',model:'mock',provider:'ollama'}]}});
    if (path.includes('/conversations/c/')) {
      if (!initialized) blockedReads++;
      if (path.endsWith('/messages')) return route.fulfill({json:{items:[]}});
      if (path.endsWith('/events')) return route.fulfill({contentType:'text/event-stream',body:''});
      if (path.endsWith('/evidence-selection')) return route.fulfill({status:403,json:{detail:{code:'KNOWLEDGE_TURN_MISMATCH'}}});
      if (path.endsWith('/matrices')) return route.fulfill({json:null});
      if (path.endsWith('/turns')) {
        if (networkFailure) return route.abort('failed');
        return route.fulfill({status:409,json:{detail:{code:'CONVERSATION_OWNER_CONFLICT'}}});
      }
    }
    return route.fulfill({json:{items:[]}});
  });
  await page.goto('/');
  await expect(page.getByLabel('研究证据选择')).toContainText('需要恢复访问授权');
  expect(blockedReads).toBe(0);
  expect(initializations).toBe(1);
  await expect(page.getByRole('link',{name:'查看访问恢复步骤'})).toHaveAttribute('href','/api/v1/workbench/owner-help');
  await page.getByLabel('消息',{exact:true}).fill('保留我的研究草稿');
  await page.getByRole('button',{name:'发送',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('需要恢复访问授权');
  await expect(page.getByLabel('消息',{exact:true})).toHaveValue('保留我的研究草稿');
  await expect(page.getByRole('alert')).not.toContainText('请检查连接');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await mkdir('../data/task56/owner-repair/screenshots',{recursive:true});
  await page.screenshot({path:`../data/task56/owner-repair/screenshots/owner-conflict-${width}.png`,fullPage:true});
  networkFailure = true;
  await page.getByRole('button',{name:'发送',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('请检查连接');
  await expect(page.getByLabel('消息',{exact:true})).toHaveValue('保留我的研究草稿');
  // Old-page evidence polling can still finish during navigation. The next
  // owner-session call count verifies renewal; first-entry ordering is checked above.
  await page.reload();
  await expect(page.getByLabel('研究证据选择')).toContainText('需要恢复访问授权');
  expect(blockedReads).toBe(0);
  expect(initializations).toBe(4); // initial entry, two submissions, refreshed entry
});
