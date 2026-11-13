import {test,expect} from '@playwright/test';
import {mkdir} from 'node:fs/promises';
import path from 'node:path';

for(const width of [1280,390]) test(`usage accounting filters prices and unknowns ${width}`,async({page})=>{
 await page.setViewportSize({width,height:1000});let writes=0,filters=0;
 const profile={id:'00000000-0000-4000-8000-000000000001',label:'测试模型',provider:'ollama',model:'fixture',base_url:'http://localhost:11434',revision:1,credential_configured:false};
 await page.route('**/api/v1/**',async route=>{
  const request=route.request(),url=new URL(request.url()),p=url.pathname;
  if(p.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(p.endsWith('/model-profiles'))return route.fulfill({json:{items:[profile],next_cursor:null}});
  if(p.endsWith('/prices')){if(request.method()==='POST'){writes++;expect(request.postDataJSON()).toMatchObject({input_per_million:'2',output_per_million:'3'});return route.fulfill({status:201,json:{id:'price',...request.postDataJSON()}});}return route.fulfill({json:{items:[]}});}
  if(p.endsWith('/usage')){if(url.searchParams.get('source')==='wiki')filters++;
   return route.fulfill({json:{items:[{id:'record',source:'wiki',profile_id:profile.id,model:'fixture',provider:'ollama',model_revision:1,status:'FAILED',started_at:'2026-11-13T01:00:00Z',duration_ms:80,project_id:null,task_id:null,input_tokens:null,output_tokens:null,total_tokens:null,cached_input_tokens:null,price_id:null,cost:null,currency:null,sdk_max_retries:0}],total:1,collection_started_at:'2026-11-13T01:00:00Z',summary:{calls:1,input_tokens:null,output_tokens:null,total_tokens:null,unknown_usage:1,unknown_cost:1,costs:{},sdk_retry_calls:0}}});}
  if(p.endsWith('/snapshot'))return route.fulfill({json:{observed_at:'2026-11-13T01:00:00Z',sources:[],counts:{},tasks:[]}});
  if(p.endsWith('/knowledge'))return route.fulfill({json:{bases:[],items:[],scope_total:0,status_counts:{}}});
  throw new Error(`Unexpected request ${request.method()} ${p}`);
 });
 await page.goto('/control-center/#usage');await expect(page.getByRole('heading',{name:'用量与费用',exact:true})).toBeVisible();
 await expect(page.getByText(/1 次调用用量未知/)).toBeVisible();await expect(page.getByLabel('调用明细').getByText('失败',{exact:true})).toBeVisible();
 await page.getByRole('combobox',{name:'调用来源',exact:true}).selectOption('wiki');await expect.poll(()=>filters).toBeGreaterThan(0);
 await page.getByRole('combobox',{name:'计价模型',exact:true}).selectOption(profile.id);await page.getByLabel('输入单价',{exact:true}).fill('2');await page.getByLabel('输出单价',{exact:true}).fill('3');
 expect(writes).toBe(0);await page.getByRole('button',{name:'保存价格版本',exact:true}).click();await expect(page.getByText('价格版本已保存，仅对之后开始的调用生效。')).toBeVisible();expect(writes).toBe(1);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
 await page.locator('main').evaluate(el=>el.scrollTop=0);expect(await page.locator('main').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);const output=path.resolve('../data/task60/screenshots');await mkdir(output,{recursive:true});await page.screenshot({path:path.join(output,`usage-${width}.png`),fullPage:true});
});
