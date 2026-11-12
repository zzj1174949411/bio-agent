import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
for (const width of [1280,390]) test(`central models synchronize into Agent and RAG ${width}px`,async({context,page})=>{
 await page.setViewportSize({width,height:1000});
 await context.addInitScript(()=>localStorage.setItem('bioagent.workbench.chat',JSON.stringify({project:'p',chat:'c'})));
 let profiles=[{id:'old',label:'原有模型',provider:'ollama',model:'qwen:old',base_url:'http://localhost:11434',credential_configured:false,revision:1}];
 let probes=0,builds=0;
 const chat={id:'c',project_id:'p',title:'研究聊天',archived:false,selected_profile_id:'old'};
 await context.route('**/api/v1/**',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname;
  if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(path.endsWith('/model-profiles')){
   if(req.method()==='POST'){expect(req.headers()['x-csrf-token']).toBe('fixture');const value={id:'new',...req.postDataJSON(),credential_configured:false,revision:1};profiles.push(value);return route.fulfill({status:201,json:value});}
   return route.fulfill({json:{items:profiles,next_cursor:null}});
  }
  if(path.includes('/model-profiles/')){
   const id=path.split('/').at(-1)!;
   if(path.endsWith('/test')){probes++;return route.fulfill({json:{ok:true}});}
   if(req.method()==='DELETE'){profiles=profiles.filter(p=>p.id!==id);return route.fulfill({status:204});}
   if(req.method()==='PATCH'){const old=profiles.find(p=>p.id===id)!;const body=req.postDataJSON();expect(body.expected_revision).toBe(old.revision);const value={...old,...body,revision:old.revision+1};profiles=profiles.map(p=>p.id===id?value:p);return route.fulfill({json:value});}
  }
  if(path.endsWith('/control-center/snapshot'))return route.fulfill({json:{observed_at:'2026-11-12T00:00:00Z',sources:[],counts:{},tasks:[]}});
  if(path.endsWith('/control-center/knowledge'))return route.fulfill({json:{bases:[],items:[],scope_total:0,status_counts:{},observed_at:'2026-11-12T00:00:00Z'}});
  if(path.endsWith('/projects'))return route.fulfill({json:{items:[{id:'p',title:'研究项目',archived:false}]}});
  if(path.endsWith('/conversations'))return route.fulfill({json:{items:[chat]}});
  if(path.endsWith('/conversations/c'))return route.fulfill({json:chat});
  if(path.endsWith('/messages'))return route.fulfill({json:{items:[]}});
  if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:''});
  if(path.endsWith('/evidence-selection'))return route.fulfill({json:{...chat,selected_evidence_bundle_ids:[]}});
  if(path.endsWith('/knowledge/bases'))return route.fulfill({json:{items:[{id:'b',name:'文献库'}]}});
  if(path.endsWith('/wiki/status'))return route.fulfill({json:null});
  if(path.endsWith('/wiki/pages'))return route.fulfill({json:{items:[],generation:null,pending_update:false,coverage:[],document_count:0,covered_document_count:0}});
  if(path.endsWith('/wiki/preflight')){const chosen=profiles.find(p=>p.id===req.postDataJSON().model_profile_id)!;return route.fulfill({json:{base_name:'文献库',document_count:1,ready_count:1,model_snapshot:{model:chosen.model,revision:chosen.revision},profile:{input_max_bytes:1000,output_max_bytes:1000,output_token_limit:100},coverage:[],synthesis_chunks:1,synthesis_total_chunks:1,required_calls:1,preflight_sha256:'fixture',unchanged:false}});}
  if(path.endsWith('/wiki/build')){builds++;return route.fulfill({status:400,json:{detail:{code:'NO_EXECUTION_IN_FIXTURE'}}});}
  if(path.endsWith('/root'))return route.fulfill({json:{root:''}});
  if(path.endsWith('/readiness'))return route.fulfill({json:{ready:false,code:'MODELS_MISSING'}});
  if(path.endsWith('/limits'))return route.fulfill({json:{max_pdf_bytes:52428800,max_files_per_request:4,max_files_per_selection:100,max_request_bytes:210763776}});
  return route.fulfill({json:{items:[]}});
 });
 const agent=await context.newPage();await agent.setViewportSize({width,height:1000});await agent.goto('/agent/');
 const selector=agent.locator('select').filter({has:agent.getByRole('option',{name:'原有模型',exact:true})});await expect(selector).toHaveValue('old');
 const draft=agent.locator('textarea').first();await draft.fill('保留研究草稿');
 const rag=await context.newPage();await rag.setViewportSize({width,height:1000});await rag.goto('/knowledge/');await rag.getByRole('button',{name:'管理文献 Wiki'}).click();
 const wiki=rag.getByRole('combobox',{name:'Wiki 构建模型'});await expect(wiki).toHaveValue('old');
 await page.goto('/control-center/#models');await expect(page.getByRole('heading',{name:'模型目录',exact:true})).toBeVisible();
 await page.getByLabel('名称',{exact:true}).fill('中台共享模型');await page.getByLabel('接口协议').selectOption('ollama');await page.getByLabel('模型',{exact:true}).fill('qwen:new');await page.getByLabel('API Base URL').fill('http://localhost:11434');await page.getByRole('button',{name:'保存模型',exact:true}).click();
 await expect(page.getByRole('button',{name:'编辑 中台共享模型'})).toBeVisible();
 await agent.bringToFront();await expect(selector.getByRole('option',{name:'中台共享模型',exact:true})).toHaveCount(1);await expect(selector).toHaveValue('old');await expect(draft).toHaveValue('保留研究草稿');
 await rag.bringToFront();await expect(wiki.getByRole('option',{name:'中台共享模型 · qwen:new',exact:true})).toHaveCount(1);await expect(wiki).toHaveValue('old');await wiki.selectOption('new');await rag.getByRole('button',{name:'预检 Wiki 构建'}).click();await expect(rag.getByRole('button',{name:'确认开始 Wiki 构建'})).toBeVisible();
 await page.bringToFront();await page.getByLabel('模型',{exact:true}).fill('qwen:new-v2');await page.getByRole('button',{name:'更新模型'}).click();await expect(page.getByRole('status').filter({hasText:'模型已保存'})).toBeVisible();
 await rag.bringToFront();await expect(wiki.getByRole('option',{name:'中台共享模型 · qwen:new-v2',exact:true})).toHaveCount(1);await expect(wiki).toHaveValue('new');await expect(rag.getByRole('button',{name:'确认开始 Wiki 构建'})).toHaveCount(0);
 await page.bringToFront();await page.getByRole('heading',{name:'模型目录',exact:true}).scrollIntoViewIfNeeded();await mkdir('../data/task61/screenshots',{recursive:true});await page.screenshot({path:`../data/task61/screenshots/models-${width}.png`,fullPage:true});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.getByRole('button',{name:'删除模型',exact:true}).click();await expect(page.getByRole('button',{name:'编辑 中台共享模型'})).toHaveCount(0);
 await rag.bringToFront();await expect(wiki).toHaveValue('');await expect(wiki.getByRole('option',{name:/中台共享模型/})).toHaveCount(0);expect(builds).toBe(0);expect(probes).toBe(0);
 await agent.close();await rag.close();
});
