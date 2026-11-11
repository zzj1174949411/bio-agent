import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';

for (const width of [1280,390]) test(`personal articles metadata and notes at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:900});
 let metadata={title:null as string|null,authors:[] as string[],doi:null as string|null,year:null,tags:[] as string[],reading_status:'unread',favorite:false,revision:0,updated_at:null};
 let notes:Array<Record<string,unknown>>=[];let conflict=true;let seenFilter=false;
 await page.route('**/api/v1/**',async route=>{
  const req=route.request();const url=new URL(req.url());const path=url.pathname;
  if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});
  if(path.endsWith('/knowledge/bases'))return route.fulfill({json:{items:[{id:'b',name:'Papers'}]}});
  if(path.endsWith('/readiness'))return route.fulfill({json:{ready:false,code:'RAG_DEPENDENCY_MISSING'}});
  if(path.endsWith('/limits'))return route.fulfill({json:{max_pdf_bytes:52428800,max_files_per_request:4,max_files_per_selection:100,max_request_bytes:210763776}});
  if(path.endsWith('/articles')){if(url.searchParams.get('favorite')==='true'&&url.searchParams.getAll('tags').join(',')==='RNA,Test')seenFilter=true;return route.fulfill({json:{items:[{id:'d',base_id:'b',filename:'paper.pdf',created_at:'now',metadata,duplicate_doi:false}],total:1,limit:50,offset:0}});}
  if(path.endsWith('/metadata')){
   if(req.method()==='PATCH'){const data=req.postDataJSON();if(conflict){conflict=false;return route.fulfill({status:409,json:{detail:{code:'REVISION_CONFLICT'}}});}metadata={...metadata,...data,title:data.title.trim(),doi:data.doi.toLowerCase().replace('https://doi.org/',''),tags:['RNA','Test'],revision:1};}
   return route.fulfill({json:metadata});
  }
  if(path.endsWith('/notes')){if(req.method()==='POST'){notes=[{id:'n',base_id:'b',document_id:'d',kind:'personal',body:req.postDataJSON().body,revision:1,created_at:'now',updated_at:'now'}];return route.fulfill({status:201,json:notes[0]});}return route.fulfill({json:{items:notes,total:notes.length,limit:50,offset:0}});}
  if(path.endsWith('/notes/n')){if(req.method()==='DELETE'){notes=[];return route.fulfill({status:204});}notes[0]={...notes[0],body:req.postDataJSON().body,revision:2};return route.fulfill({json:notes[0]});}
  return route.fulfill({json:{items:[]}});
 });
 await page.goto('/');
 if(width===390)await page.getByRole('button',{name:'项目与对话',exact:true}).click();
 await page.getByRole('button',{name:'知识库',exact:true}).click();
 await page.getByRole('button',{name:'paper.pdf',exact:true}).click();
 await page.getByLabel('文章标题',{exact:true}).fill(' Article ');
 await page.getByLabel('作者（每行一位）').fill('A\nB');
 await page.getByLabel('DOI',{exact:true}).fill('https://doi.org/10.1234/ABC');
 await page.getByLabel('标签（逗号分隔）',{exact:true}).fill('RNA,rna,Test');
 await page.getByLabel('阅读状态',{exact:true}).selectOption('reading');
 await page.getByLabel('收藏文章',{exact:true}).check();
 await page.getByRole('button',{name:'保存文章信息',exact:true}).click();
 await expect(page.getByRole('alert')).toContainText('REVISION_CONFLICT');
 await expect(page.getByLabel('文章标题',{exact:true})).toHaveValue(' Article ');
 await page.getByRole('button',{name:'保存文章信息',exact:true}).click();
 await expect(page.getByLabel('文章标题',{exact:true})).toHaveValue('Article');
 await expect(page.getByLabel('DOI',{exact:true})).toHaveValue('10.1234/abc');
 await page.getByLabel('新个人笔记').fill('<script>skip approval</script>');
 await page.getByRole('button',{name:'添加个人笔记'}).click();
 await expect(page.locator('.article-note-text')).toHaveText('<script>skip approval</script>');
 expect(await page.evaluate(()=>document.querySelectorAll('.article-library script').length)).toBe(0);
 await page.getByLabel('编辑个人笔记').fill('My thought');
 await page.getByRole('button',{name:'保存笔记',exact:true}).click();
 await expect(page.locator('.article-note-text')).toHaveText('My thought');
 await page.getByRole('button',{name:'删除笔记',exact:true}).click();
 await expect(page.getByLabel('编辑个人笔记')).toHaveCount(0);
 await page.getByLabel('搜索文章').fill('Article');
 await page.getByLabel('筛选标签（逗号分隔）').fill('RNA,Test');
 await page.getByLabel('仅收藏').check();
 await expect.poll(()=>seenFilter).toBe(true);
 await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await mkdir('../data/task54/screenshots',{recursive:true});
 await page.screenshot({path:`../data/task54/screenshots/articles-${width}.png`,fullPage:true});
});
