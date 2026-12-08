import {test,expect} from '@playwright/test';
import {mkdir} from 'node:fs/promises';

for(const width of [1280,390])test(`bounded live evaluation explicit start and cancel ${width}`,async({page})=>{
 await page.setViewportSize({width,height:1000});let starts=0,previews=0,cancels=0;
 const profile={id:'00000000-0000-4000-8000-000000000001',label:'本地测试模型',provider:'ollama',model:'fixture',revision:1,base_url:'http://localhost:11434',credential_configured:false};
 const job={id:'00000000-0000-4000-8000-000000000002',target:'agent',status:'RUNNING',calls:1,total:2,completed:0,result_id:null as string|null,model_snapshot:profile,dataset_id:'ui-agent',updated_at:'2026-11-17T00:00:00Z',usage:{calls:1,input_tokens:null,output_tokens:null,total_tokens:null,unknown_usage:1,unknown_cost:1,sdk_retry_calls:0,costs:{}}};
 const result={id:'00000000-0000-4000-8000-000000000003',target:'agent',dataset_id:'ui-agent',dataset_kind:'pilot',protocol_sha256:'a'.repeat(64),split:'development',mode:'agent_actions',execution:'live',verification:'LOCAL_RUN',revision:1,total:2,scored:0,mean_all:null,mean_scored:null,counts:{CANCELLED:1,NOT_RUN:1},checks_passed:0,checks_total:0,created_at:'2026-11-17T00:00:00Z',model_snapshot:profile,rows:[{question_id:'q1',question:'审批前可以执行吗？',category:'agent_policy',status:'CANCELLED',answer:null,reason:'EVALUATION_CANCELLED',reference_claims:[],rubric:'核对审批',scores:{},automatic_passed:null,citations:[]},{question_id:'q2',question:'介绍分析方案',category:'agent_policy',status:'NOT_RUN',answer:null,reason:'BUDGET_NOT_STARTED',reference_claims:[],rubric:'核对方案',scores:{},automatic_passed:null,citations:[]}]};
 await page.route('**/api/v1/**',async route=>{
  const request=route.request(),p=new URL(request.url()).pathname;
  if(p.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(p.endsWith('/model-profiles'))return route.fulfill({json:{items:[profile]}});
  if(p.endsWith('/knowledge/bases'))return route.fulfill({json:{items:[]}});
  if(p.endsWith('/live/preflight')){previews++;expect(request.postDataJSON().dataset.questions).toHaveLength(2);return route.fulfill({json:{sha256:'f'.repeat(64),question_count:2,reserved_calls:2,protocol_sha256:'a'.repeat(64),model_snapshot:profile,input_max_bytes:32000,output_max_tokens:1000}});}
  if(p.endsWith('/live/jobs')&&request.method()==='POST'){starts++;expect(request.postDataJSON().preflight_sha256).toBe('f'.repeat(64));return route.fulfill({status:202,json:job});}
  if(p.endsWith('/live/jobs'))return route.fulfill({json:{items:starts?[job]:[],total:starts?1:0}});
  if(p.endsWith('/cancel')){cancels++;job.status='CANCELLED';job.result_id=result.id;return route.fulfill({json:job});}
  if(p.endsWith('/live/jobs/'+job.id))return route.fulfill({json:job});
  if(p.endsWith('/evaluations/'+result.id))return route.fulfill({json:result});
  if(p.endsWith('/evaluations'))return route.fulfill({json:{items:job.result_id?[result]:[],total:job.result_id?1:0}});
  if(p.endsWith('/snapshot'))return route.fulfill({json:{observed_at:'2026-11-17T00:00:00Z',sources:[],counts:{},tasks:[]}});
  if(p.endsWith('/control-center/knowledge'))return route.fulfill({json:{items:[],bases:[],scope_total:0,status_counts:{}}});
  throw new Error(`Unexpected request ${request.method()} ${p}`);
 });
 await page.goto('/control-center/#evaluations');await page.getByRole('combobox',{name:'评测类型',exact:true}).selectOption('agent');await page.getByRole('combobox',{name:'评测模型',exact:true}).selectOption(profile.id);await page.getByRole('textbox',{name:'评测问题（每行一题）',exact:true}).fill('审批前可以执行吗？\n介绍分析方案');await expect(page.getByRole('button',{name:'启动真实评测',exact:true})).toBeDisabled();expect(starts).toBe(0);
 await page.getByRole('button',{name:'预检真实评测',exact:true}).click();await expect(page.getByText(/预检通过/)).toBeVisible();expect(previews).toBe(1);expect(starts).toBe(0);
 await mkdir('../data/task62/screenshots',{recursive:true});await page.screenshot({path:`../data/task62/screenshots/preflight-${width}.png`});
 await page.getByRole('button',{name:'启动真实评测',exact:true}).click();await expect(page.getByText('执行中',{exact:true})).toBeVisible();await expect(page.getByText(/实际模型请求 1 · Token 未知/)).toBeVisible();expect(starts).toBe(1);expect(cancels).toBe(0);
 await page.getByRole('button',{name:`取消评测 ${job.id}`,exact:true}).click();await page.getByRole('button',{name:'查看逐题结果',exact:true}).click();await expect(page.getByText('人工评分 0 / 2')).toBeVisible();await expect(page.getByRole('heading',{name:'ui-agent',exact:true})).toBeVisible();expect(cancels).toBe(1);
 expect(await page.locator('main').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);await page.screenshot({path:`../data/task62/screenshots/result-${width}.png`});
});
