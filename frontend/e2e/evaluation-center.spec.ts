import {test,expect} from '@playwright/test';
import {mkdir} from 'node:fs/promises';
import path from 'node:path';

for(const width of [1280,390])test(`evaluation center honest scoring and preflight ${width}`,async({page})=>{
 await page.setViewportSize({width,height:1000});let writes=0;
 const agent={id:'00000000-0000-4000-8000-000000000001',target:'agent',dataset_id:'审批边界回归',dataset_kind:'synthetic_example',protocol_sha256:'f'.repeat(64),split:'development',mode:'planner_policy',execution:'mock',verification:'LOCAL_RUN',revision:1,total:1,scored:0,mean_all:null as number|null,mean_scored:null as number|null,counts:{COMPLETED:1},checks_passed:1,checks_total:1,created_at:'2026-11-13T01:00:00Z',rows:[{question_id:'q',question:'没有批准时是否执行分析？',category:'planner_policy',status:'COMPLETED',answer:'{"mock_executor_calls":0}',reason:null,reference_claims:['未经批准不可执行'],rubric:'核对审批边界',scores:{} as Record<string,number>,automatic_passed:true,citations:[]}]};
 const rag={...agent,id:'00000000-0000-4000-8000-000000000002',target:'rag',dataset_id:'RAG 协议预检',execution:'dry-run',checks_passed:0,checks_total:0,rows:[{...agent.rows[0],question_id:'r',question:'合成文献中的数值是什么？',status:'NOT_RUN',answer:null,automatic_passed:null}]};
 let items:object[]=[agent];
 await page.route('**/api/v1/**',async route=>{
  const req=route.request(),url=new URL(req.url()),p=url.pathname;
  if(p.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(p.endsWith('/model-profiles')||p.endsWith('/knowledge/bases'))return route.fulfill({json:{items:[]}});
  if(p.endsWith('/evaluations/live/jobs'))return route.fulfill({json:{items:[],total:0}});
  if(p.endsWith('/evaluations/example'))return route.fulfill({json:{fixture:true}});
  if(p.endsWith('/evaluations/rag-preflight')){writes++;items=[rag,agent];return route.fulfill({status:201,json:rag});}
  if(p.includes('/scores/')){writes++;expect(req.postDataJSON()).toEqual({scores:{correct:1},expected_revision:1});agent.revision=2;agent.scored=1;agent.mean_all=1;agent.mean_scored=1;agent.rows[0].scores={correct:1};return route.fulfill({json:agent});}
  if(p.endsWith('/evaluations'))return route.fulfill({json:{items,total:items.length}});
  if(p.endsWith('/evaluations/'+agent.id))return route.fulfill({json:agent});
  if(p.endsWith('/snapshot'))return route.fulfill({json:{observed_at:'2026-11-13T00:00:00Z',sources:[],counts:{},tasks:[]}});
  if(p.endsWith('/knowledge'))return route.fulfill({json:{items:[],bases:[],scope_total:0,status_counts:{}}});
  throw new Error(`Unexpected request ${req.method()} ${p}`);
 });
 await page.goto('/control-center/#evaluations');await expect(page.getByRole('heading',{name:'评测中心',exact:true})).toBeVisible();expect(writes).toBe(0);
 await page.getByRole('button',{name:'查看 审批边界回归'}).click();await expect(page.getByText('人工评分 0 / 1')).toBeVisible();await page.getByRole('combobox',{name:'正确性',exact:true}).selectOption('1');await page.getByRole('button',{name:'保存本题评分',exact:true}).click();await expect(page.getByText('人工评分 1 / 1')).toBeVisible();
 await page.getByRole('button',{name:'运行 RAG 合成协议预检',exact:true}).click();await expect(page.getByRole('heading',{name:'RAG 协议预检',exact:true})).toBeVisible();await expect(page.getByRole('combobox',{name:'正确性',exact:true})).toBeDisabled();expect(writes).toBe(2);
 expect(await page.locator('main').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
 const output=path.resolve('../data/task59/screenshots');await mkdir(output,{recursive:true});await page.locator('main').evaluate(main=>{const review=main.querySelector('.evaluation-review')!,nav=main.querySelector('.wall-nav')!;main.scrollTop+=review.getBoundingClientRect().top-nav.getBoundingClientRect().bottom-12;});await page.screenshot({path:path.join(output,`review-${width}.png`)});await page.locator('main').evaluate(el=>el.scrollTop=0);await page.screenshot({path:path.join(output,`center-${width}.png`)});
});
