import {test,expect} from '@playwright/test';
import {mkdir} from 'node:fs/promises';
for(const width of [1280,390])test(`one API connection synchronizes multiple model variants ${width}px`,async({context,page})=>{
 await page.setViewportSize({width,height:1000});await context.addInitScript(()=>localStorage.setItem('bioagent.workbench.chat',JSON.stringify({project:'p',chat:'c'})));
 let connections=[{id:'old-c',label:'原有连接',provider:'ollama',base_url:'http://localhost:11434',credential_configured:false,revision:1,read_only:false,model_count:1}];
 let profiles=[{id:'old',connection_id:'old-c',connection_label:'原有连接',label:'原有模型',provider:'ollama',model:'qwen:old',base_url:'http://localhost:11434',credential_configured:false,revision:1}];
 let creates=0,credentials=0,discoveries=0,probes=0,builds=0;
 const chat={id:'c',project_id:'p',title:'研究聊天',archived:false,selected_profile_id:'old'};
 await context.route('**/api/v1/**',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname;
  if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(path.endsWith('/model-connections')){if(req.method()==='POST'){creates++;const value={...req.postDataJSON(),id:'gateway',provider:'openai_compatible',revision:1,read_only:false,model_count:0,credential_configured:false};connections.push(value);return route.fulfill({status:201,json:value});}return route.fulfill({json:{items:connections}});}
  if(path.includes('/model-connections/')){
   const id=path.split('/model-connections/')[1].split('/')[0],connection=connections.find(c=>c.id===id)!;
   if(path.endsWith('/credential')){credentials++;expect(req.postDataJSON().key).toBe('synthetic-key');connection.credential_configured=true;connection.revision++;return route.fulfill({json:connection});}
   if(path.endsWith('/catalog'))return route.fulfill({json:{items:[],connection_revision:connection.revision,observed_at:null}});
   if(path.endsWith('/discover')){discoveries++;expect(req.postDataJSON().expected_revision).toBe(connection.revision);return route.fulfill({json:{items:[{id:'model-a',display_name:'型号 A',tools_supported:null},{id:'model-b',display_name:'型号 B',tools_supported:null}],connection_revision:connection.revision,observed_at:'fixture'}});}
   if(path.endsWith('/models')){const data=req.postDataJSON();expect(data).not.toHaveProperty('key');const profile={id:data.model,connection_id:id,connection_label:connection.label,label:data.model,provider:connection.provider,model:data.model,base_url:connection.base_url,credential_configured:connection.credential_configured,revision:1};profiles.push(profile);connection.model_count++;return route.fulfill({status:201,json:profile});}
   if(req.method()==='PATCH'){expect(req.postDataJSON().expected_revision).toBe(connection.revision);Object.assign(connection,req.postDataJSON());connection.revision++;profiles=profiles.map(p=>p.connection_id===id?{...p,base_url:connection.base_url,revision:p.revision+1}:p);return route.fulfill({json:connection});}
  }
  if(path.endsWith('/model-profiles'))return route.fulfill({json:{items:profiles,next_cursor:null}});
  if(path.includes('/model-profiles/')){if(path.endsWith('/test')){probes++;return route.fulfill({json:{ok:true}});}if(req.method()==='DELETE'){const id=path.split('/').at(-1)!;const profile=profiles.find(p=>p.id===id)!;connections.find(c=>c.id===profile.connection_id)!.model_count--;profiles=profiles.filter(p=>p.id!==id);return route.fulfill({status:204});}}
  if(path.endsWith('/snapshot'))return route.fulfill({json:{observed_at:'2026-11-17T00:00:00Z',sources:[],counts:{},tasks:[]}});
  if(path.endsWith('/control-center/knowledge'))return route.fulfill({json:{bases:[],items:[],scope_total:0,status_counts:{}}});
  if(path.endsWith('/projects'))return route.fulfill({json:{items:[{id:'p',title:'研究项目',archived:false}]}});
  if(path.endsWith('/conversations'))return route.fulfill({json:{items:[chat]}});
  if(path.endsWith('/conversations/c'))return route.fulfill({json:chat});
  if(path.endsWith('/messages'))return route.fulfill({json:{items:[]}});
  if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:''});
  if(path.endsWith('/matrices'))return route.fulfill({json:null});
  if(path.endsWith('/bases'))return route.fulfill({json:{items:[{id:'b',name:'文献库'}]}});
  if(path.endsWith('/wiki/status'))return route.fulfill({json:null});
  if(path.endsWith('/wiki/pages'))return route.fulfill({json:{items:[],generation:null,pending_update:false,coverage:[],document_count:0,covered_document_count:0}});
  if(path.endsWith('/wiki/preflight')){const chosen=profiles.find(p=>p.id===req.postDataJSON().model_profile_id)!;return route.fulfill({json:{base_name:'文献库',document_count:1,ready_count:1,model_snapshot:{model:chosen.model,revision:chosen.revision},profile:{input_max_bytes:1000,output_max_bytes:1000,output_token_limit:100},coverage:[],synthesis_chunks:1,synthesis_total_chunks:1,required_calls:1,preflight_sha256:'fixture',unchanged:false}});}
  if(path.endsWith('/wiki/build')){builds++;return route.fulfill({status:400,json:{detail:{code:'NO_EXECUTION_IN_FIXTURE'}}});}
  if(path.endsWith('/root'))return route.fulfill({json:{root:''}});
  if(path.endsWith('/readiness'))return route.fulfill({json:{ready:false,code:'MODELS_MISSING'}});
  if(path.endsWith('/limits'))return route.fulfill({json:{max_pdf_bytes:52428800,max_files_per_request:4,max_files_per_selection:100,max_request_bytes:210763776}});
  return route.fulfill({json:{items:[]}});
 });
 const agent=await context.newPage();await agent.setViewportSize({width,height:1000});await agent.goto('/agent/');const selector=agent.getByRole('combobox',{name:'本轮模型'});await expect(selector).toHaveValue('old');const draft=agent.getByRole('textbox',{name:'消息'});await draft.fill('保留研究草稿');
 const rag=await context.newPage();await rag.setViewportSize({width,height:1000});await rag.goto('/knowledge/');await rag.getByRole('button',{name:'管理文献 Wiki'}).click();const wiki=rag.getByRole('combobox',{name:'Wiki 构建模型'});await expect(wiki).toHaveValue('old');
 await page.goto('/control-center/#models');await page.getByRole('textbox',{name:'服务名称'}).fill('公司网关');await page.getByRole('textbox',{name:'接口地址'}).fill('https://fixture.invalid/v1');await page.getByLabel('连接 API Key').fill('synthetic-key');await page.getByRole('button',{name:'保存连接并获取型号'}).click();await page.getByRole('button',{name:'启用型号 model-a'}).click();await expect(page.getByText('已启用型号 · 1')).toBeVisible();await page.getByRole('button',{name:'启用型号 model-b'}).click();await expect(page.getByText('已启用型号 · 2')).toBeVisible();expect(creates).toBe(1);expect(credentials).toBe(1);expect(discoveries).toBe(1);
 await agent.bringToFront();await expect(selector.getByRole('option',{name:'公司网关 · model-a',exact:true})).toHaveCount(1);await expect(selector.getByRole('option',{name:'公司网关 · model-b',exact:true})).toHaveCount(1);await expect(selector).toHaveValue('old');await expect(draft).toHaveValue('保留研究草稿');
 await rag.bringToFront();await expect(wiki.getByRole('option',{name:'公司网关 · model-a',exact:true})).toHaveCount(1);await wiki.selectOption('model-a');await rag.getByRole('button',{name:'预检 Wiki 构建'}).click();await expect(rag.getByRole('button',{name:'确认开始 Wiki 构建'})).toBeVisible();
 await page.bringToFront();await page.getByRole('textbox',{name:'接口地址'}).fill('https://fixture.invalid/v2');await page.getByRole('button',{name:'保存连接并获取型号'}).click();await expect.poll(()=>discoveries).toBe(2);await rag.bringToFront();await expect(rag.getByRole('button',{name:'确认开始 Wiki 构建'})).toHaveCount(0);await expect(wiki).toHaveValue('model-a');
 await page.bringToFront();await mkdir('../data/task63/screenshots',{recursive:true});await page.screenshot({path:`../data/task63/screenshots/connections-${width}.png`,fullPage:true});expect(await page.locator('main').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
 await page.locator('.enabled-variant').filter({has:page.locator('code',{hasText:'model-a'})}).getByRole('button',{name:'禁用型号'}).click();await rag.bringToFront();await expect(wiki).toHaveValue('');await expect(wiki.getByRole('option',{name:'公司网关 · model-b',exact:true})).toHaveCount(1);expect(probes).toBe(0);expect(builds).toBe(0);expect(credentials).toBe(1);await agent.close();await rag.close();
});
