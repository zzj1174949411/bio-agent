import {test,expect} from '@playwright/test';
import {mkdirSync} from 'node:fs';
for(const width of [1280,390]) test(`sidebar lifecycle ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});const projects=[{id:'p',title:'交互验收项目',archived:false,deleted:false}];const chats=[{id:'c',project_id:'p',title:'菜单验收对话',archived:false,deleted:false,selected_profile_id:null}];
 await page.route('**/api/v1/**',async route=>{const request=route.request(),u=new URL(request.url()),path=u.pathname; if(path.endsWith('/bootstrap'))return route.fulfill({json:{csrf_token:'fixture'}});if(path.endsWith('/projects'))return route.fulfill({json:{items:projects}});if(path.endsWith('/conversations'))return route.fulfill({json:{items:chats}});
 const item=path.includes('/projects/p')?projects[0]:path.includes('/conversations/c')?chats[0]:null;if(item&&request.method()==='PATCH'){Object.assign(item,request.postDataJSON());return route.fulfill({json:item});}if(item&&request.method()==='DELETE'){item.deleted=true;return route.fulfill({json:item});}if(item&&path.endsWith('/restore')){item.deleted=false;return route.fulfill({json:item});}if(path.endsWith('/events'))return route.fulfill({contentType:'text/event-stream',body:''});if(path.endsWith('/matrices'))return route.fulfill({json:null});return route.fulfill({json:{items:[]}});});

 await page.goto('/agent/');const sidebar=page.getByRole('complementary');
 const mobile=async()=>{if(width===390&&!await sidebar.isVisible())await page.getByRole('button',{name:'项目与对话',exact:true}).click();};
 const closeMobile=async()=>{if(width===390&&await sidebar.isVisible())await page.getByRole('button',{name:'关闭项目栏',exact:true}).click();};
 const data=async(trash=false)=>{await mobile();await page.getByRole('button',{name:'设置',exact:true}).click();await page.getByRole('tab',{name:'数据管理',exact:true}).click();await page.getByRole('tab',{name:trash?'回收站':'已归档',exact:true}).click();await expect(page.getByRole('button',{name:'刷新列表',exact:true})).toBeEnabled();};
 const menu=async(chat=false)=>{await mobile();await page.getByLabel(chat?'聊天操作 菜单验收对话':'项目操作 交互验收项目').click();};
 const recover=async(chat=false)=>{await closeMobile();const button=page.getByRole('button',{name:chat?'恢复聊天 菜单验收对话':'恢复项目 交互验收项目',exact:true});await expect(button).toBeVisible({timeout:2000});await button.click();await expect(button).toHaveCount(0);};
 await mobile();await expect(sidebar.getByRole('button',{name:'已归档',exact:true})).toHaveCount(0);await expect(sidebar.getByRole('button',{name:'回收站',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'菜单验收对话',exact:true}).click();await page.getByRole('textbox',{name:'消息',exact:true}).fill('设置往返与折叠后保留的草稿');await mobile();
 const project=page.getByRole('button',{name:'交互验收项目',exact:true});await project.click();await expect(project).toHaveAttribute('aria-expanded','false');await expect(page.getByRole('textbox',{name:'消息',exact:true})).toHaveValue('设置往返与折叠后保留的草稿');await project.click();
 await menu();await expect(page.getByLabel('项目名称 交互验收项目')).toHaveCount(0);await page.getByRole('button',{name:'重命名交互验收项目',exact:true}).click();await page.getByLabel('项目名称 交互验收项目').fill('编辑留存');await page.getByRole('heading',{name:'Bio-Agent',exact:true}).click();await expect(page.getByLabel('项目名称 交互验收项目')).toHaveCount(0);
 await menu();await page.keyboard.press('Escape');await expect(page.getByLabel('项目操作 交互验收项目')).toBeFocused();
 await data();await page.getByRole('button',{name:'返回聊天',exact:true}).click();await expect(page.getByRole('textbox',{name:'消息',exact:true})).toHaveValue('设置往返与折叠后保留的草稿');await data();
 await menu(true);await page.getByRole('button',{name:'归档菜单验收对话',exact:true}).click();await closeMobile();await expect(page.getByRole('button',{name:'恢复聊天 菜单验收对话',exact:true})).toBeVisible();
 mkdirSync('../data/sidebar-repair/screenshots',{recursive:true});await page.screenshot({path:`../data/sidebar-repair/screenshots/settings-data-${width}.png`});await recover(true);
 await page.getByRole('tab',{name:'回收站',exact:true}).click();await menu(true);await page.getByRole('button',{name:'删除菜单验收对话',exact:true}).click();await expect(page.getByRole('dialog')).toContainText('设置 → 数据管理 → 回收站');await page.getByRole('button',{name:'取消',exact:true}).click();await page.getByRole('button',{name:'删除菜单验收对话',exact:true}).click();await page.getByRole('button',{name:'移入回收站',exact:true}).click();await recover(true);
 await page.getByRole('tab',{name:'已归档',exact:true}).click();await menu();await page.getByRole('button',{name:'归档交互验收项目',exact:true}).click();await recover();
 await page.getByRole('tab',{name:'回收站',exact:true}).click();await menu();await page.getByRole('button',{name:'删除交互验收项目',exact:true}).click();await page.getByRole('button',{name:'移入回收站',exact:true}).click();await recover();
 await page.getByRole('button',{name:'返回聊天',exact:true}).click();await mobile();await page.getByRole('button',{name:'菜单验收对话',exact:true}).click();await expect(page.getByRole('textbox',{name:'消息',exact:true})).toHaveValue('设置往返与折叠后保留的草稿');await menu();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`../data/sidebar-repair/screenshots/sidebar-${width}.png`});
});
