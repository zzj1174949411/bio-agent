import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
// Mock HTTP fixture: server correctness is checked separately by SQLite/TestClient tests.
for (const width of [1280,390]) test(`Mock evidence discussion and research note loop ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:900});
 let selected:string[]=[];let stale=false;let submitted=false;let notes:Array<Record<string,unknown>>=[];
 const chat=()=>({id:'c',project_id:'p',title:'研究对话',archived:false,selected_profile_id:'model',selected_evidence_bundle_ids:selected});
 const ref={chunk_id:'chunk',document_id:'d',base_id:'b',page:1};
 const metadata={title:null,authors:[],doi:null,year:null,tags:[],reading_status:'unread',favorite:false,revision:0,updated_at:null};
 await page.addInitScript(()=>localStorage.setItem('bioagent.workbench.chat',JSON.stringify({project:'p',chat:'c'})));
 await page.route('**/api/v1/**',async route=>{
  const req=route.request();const path=new URL(req.url()).pathname;
  if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(path.endsWith('/projects'))return route.fulfill({json:{items:[{id:'p',title:'Paper project',archived:false}]}});
  if(path.endsWith('/conversations'))return route.fulfill({json:{items:[chat()]}});
  if(path.endsWith('/conversations/c')){selected=req.postDataJSON().selected_evidence_bundle_ids;return route.fulfill({json:chat()});}
  if(path.endsWith('/evidence-selection'))return route.fulfill({json:chat()});
  if(path.endsWith('/evidence-bundles')||path.endsWith('/evidence-bundles/bundle'))return route.fulfill(stale?{status:409,json:{detail:{code:'EVIDENCE_STALE'}}}:{json:{id:'bundle',turn_id:'t',ask_id:'ask',items:[{reference:ref,quote:'Verified original <script>bad()</script>'}]}});
  if(path.endsWith('/model-profiles'))return route.fulfill({json:{items:[{id:'model',label:'Mock',model:'mock',provider:'ollama'}]}});
  if(path.endsWith('/knowledge/bases'))return route.fulfill({json:{items:[{id:'b',name:'Papers'}]}});
  if(path.endsWith('/readiness'))return route.fulfill({json:{ready:true,code:'OK'}});
  if(path.endsWith('/limits'))return route.fulfill({json:{max_pdf_bytes:1000,max_files_per_request:4,max_files_per_selection:100,max_request_bytes:4000}});
  if(path.endsWith('/articles'))return route.fulfill({json:{items:[{id:'d',filename:'paper.pdf',base_id:'b',created_at:'now',metadata}],total:1,limit:50,offset:0}});
  if(path.endsWith('/metadata'))return route.fulfill({json:metadata});
  if(path.endsWith('/documents'))return route.fulfill({json:{items:[{id:'d',base_id:'b',filename:'paper.pdf',status:'READY',job:{status:'PARSED',progress:100},warnings:[]}]}});
  if(path.endsWith('/index')&&req.method()==='POST'){stale=true;return route.fulfill({json:{}});}
  if(path.endsWith('/notes')){if(req.method()==='POST'){notes.push({...req.postDataJSON(),id:'n',revision:1,source_status:'valid',source_content:{answer:'linked answer'}});return route.fulfill({status:201,json:notes[0]});}return route.fulfill({json:{items:notes.map(n=>({...n,source_status:stale?'stale':'valid',source_content:stale?null:n.source_content})),total:notes.length,limit:50,offset:0}});}
  if(path.endsWith('/messages'))return route.fulfill({json:{items:[{id:'m',role:'assistant',content:'',turn_id:'t',knowledge_ask_id:'ask',dataset_ids:[]}]}});
  if(path.endsWith('/turns')&&req.method()==='POST'){expect(selected).toEqual(['bundle']);submitted=true;return route.fulfill({status:202,json:{id:'t',status:'COMPLETED',run_id:null,input_revision:0,pending_input:null,frozen_evidence_bundle_ids:selected}});}
  if(path.endsWith('/turns/t'))return route.fulfill({json:{id:'t',status:'COMPLETED',run_id:null,input_revision:0,pending_input:null}});
  if(path.endsWith('/knowledge'))return route.fulfill({json:stale?{id:'ask',status:'FAILED',error_code:'EVIDENCE_STALE',citations:[],evidence:[],fixed_scope:[]}:{id:'ask',status:'COMPLETED',answer:'Mock cited answer',fixed_scope:['b'],citations:[ref],evidence:[{reference:ref,chunk:{id:'chunk',text:'Verified original <script>bad()</script>',section:[],kind:'text'}}]}});
  if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:''});
  if(path.endsWith('/matrices'))return route.fulfill({json:null});
  return route.fulfill({json:{items:[]}});
 });
 await page.goto('/');
 const knowledge=async()=>{if(width===390)await page.getByRole('button',{name:'项目与对话',exact:true}).click();await page.getByRole('button',{name:'知识库',exact:true}).click();};
 await knowledge();await page.getByRole('button',{name:'paper.pdf',exact:true}).click();
 await page.getByRole('button',{name:'返回聊天',exact:true}).click();
 await page.getByLabel('选择第 1 页引用').check();await page.getByRole('button',{name:'用于当前研究',exact:true}).click();
 await expect(page.getByLabel('研究证据选择')).toContainText('有效证据');
 await page.getByLabel('消息',{exact:true}).fill('Discuss the selected paper');await page.getByRole('button',{name:'发送',exact:true}).click();await expect.poll(()=>submitted).toBe(true);
 await page.getByLabel('来源批注或研究笔记').fill('<script>My interpretation</script>');await page.getByRole('button',{name:'保存研究笔记',exact:true}).click();await expect(page.getByText('笔记已显式保存。')).toBeVisible();
 await page.reload();await expect(page.getByLabel('研究证据选择')).toContainText('有效证据');await mkdir('../data/task56/screenshots',{recursive:true});await page.screenshot({path:`../data/task56/screenshots/selected-${width}.png`,fullPage:true});
 await knowledge();await page.getByRole('button',{name:'paper.pdf',exact:true}).click();await expect(page.locator('.article-note-text')).toHaveText('<script>My interpretation</script>');
 // Simulate the source rebuild fixture response, then use the actual refresh UI.
 stale=true;await page.getByRole('button',{name:'重新读取笔记'}).click();await expect(page.getByText(/来源失效/)).toBeVisible();
 await page.getByLabel('编辑个人笔记').fill('still editable');expect(await page.locator('script').count()).toBeLessThan(5);
 await mkdir('../data/task56/screenshots',{recursive:true});await page.screenshot({path:`../data/task56/screenshots/evidence-${width}.png`,fullPage:true});
 await page.getByRole('button',{name:'返回聊天',exact:true}).click();await expect(page.getByLabel('研究证据选择')).toContainText('来源失效');await expect(page.locator('.knowledge-answer-text')).toHaveCount(0);
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});
