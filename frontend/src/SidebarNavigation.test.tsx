import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { App } from './App';
import { ApiClient } from './api/client';
const projects=[{id:'a',title:'项目A',archived:false},{id:'b',title:'项目B',archived:false}];
const chat=(id:string,p:string,archived=false)=>({id,project_id:p,title:id,archived,selected_profile_id:null});
function setup(){localStorage.clear();const api=new ApiClient();vi.spyOn(api,'bootstrap').mockResolvedValue();vi.spyOn(api,'projects').mockResolvedValue({items:projects});vi.spyOn(api,'profiles').mockResolvedValue({items:[]});vi.spyOn(api,'knowledgeBases').mockResolvedValue({items:[]});vi.spyOn(api,'skillRoot').mockResolvedValue({root:'',configured:false});vi.spyOn(api,'skills').mockResolvedValue({items:[]});vi.spyOn(api,'mcpServers').mockResolvedValue({items:[]});vi.spyOn(api,'tools').mockResolvedValue({items:[]});return api;}
function openData(trash=false){fireEvent.click(screen.getByRole('button',{name:'设置'}));fireEvent.click(screen.getByRole('tab',{name:'数据管理'}));if(trash)fireEvent.click(screen.getByRole('tab',{name:'回收站'}));}
test('deleting inactive A does not discard in-flight B conversations',async()=>{
 const api=setup();let finish!:(value:unknown)=>void;vi.spyOn(api,'conversations').mockImplementation((id)=>id==='a'?Promise.resolve({items:[]}):new Promise(resolve=>{finish=resolve as never;}));vi.spyOn(api,'deleteProject').mockResolvedValue({...projects[0],deleted:true});
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});fireEvent.click(screen.getByRole('button',{name:'项目B'}));fireEvent.click(screen.getByLabelText('项目操作 项目A'));fireEvent.click(screen.getByRole('button',{name:'删除项目A'}));fireEvent.click(screen.getByRole('button',{name:'移入回收站'}));await screen.findByRole('status');await act(async()=>{finish({items:[chat('B聊天','b')]});});expect(screen.getByRole('button',{name:'B聊天'})).toBeVisible();
});
test('a late archived A restoration cannot replace B conversation list',async()=>{
 const api=setup();vi.spyOn(api,'conversations').mockImplementation(async(id)=>({items:id==='a'?[chat('A旧聊天','a',true)]:[chat('B聊天','b')]}));let finish!:(v:unknown)=>void;vi.spyOn(api,'updateConversation').mockImplementation(()=>new Promise(resolve=>{finish=resolve as never;}));
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});openData();await screen.findByRole('button',{name:'恢复聊天 A旧聊天'});fireEvent.click(screen.getByRole('button',{name:'恢复聊天 A旧聊天'}));fireEvent.click(screen.getByRole('button',{name:'项目B'}));await screen.findByRole('button',{name:'B聊天'});await act(async()=>{finish(chat('A旧聊天','a'));});expect(screen.getByRole('button',{name:'B聊天'})).toBeVisible();
});

test.each(['archive-chat','trash-chat','trash-project'])('an already open catalog revalidates after %s and recovery',async(kind)=>{
 const api=setup(),rows=projects.map(p=>({...p,deleted:false})),chats=[{...chat('A聊天','a'),deleted:false}];
 vi.mocked(api.projects).mockImplementation(async()=>({items:rows.map(p=>({...p}))}));
 const reads=vi.spyOn(api,'conversations').mockImplementation(async(id)=>({items:chats.filter(c=>c.project_id===id).map(c=>({...c}))}));
 vi.spyOn(api,'updateConversation').mockImplementation(async(id,payload)=>{Object.assign(chats.find(c=>c.id===id)!,payload);return {...chats[0]};});
 vi.spyOn(api,'deleteConversation').mockImplementation(async()=>{chats[0].deleted=true;return {...chats[0]};});
 vi.spyOn(api,'restoreConversation').mockImplementation(async()=>{chats[0].deleted=false;return {...chats[0]};});
 vi.spyOn(api,'deleteProject').mockImplementation(async()=>{rows[0].deleted=true;return {...rows[0]};});
 vi.spyOn(api,'restoreProject').mockImplementation(async()=>{rows[0].deleted=false;return {...rows[0]};});
 render(<App api={api}/>);await screen.findByRole('button',{name:'A聊天'});openData(kind!=='archive-chat');await screen.findByText('暂无记录。');
 const before=reads.mock.calls.length;
 fireEvent.click(screen.getByLabelText(kind==='trash-project'?'项目操作 项目A':'聊天操作 A聊天'));
 if(kind==='archive-chat')fireEvent.click(screen.getByRole('button',{name:'归档A聊天'}));else{fireEvent.click(screen.getByRole('button',{name:kind==='trash-project'?'删除项目A':'删除A聊天'}));fireEvent.click(screen.getByRole('button',{name:'移入回收站'}));}
 const recovery=await screen.findByRole('button',{name:kind==='trash-project'?'恢复项目 项目A':'恢复聊天 A聊天'});expect(reads.mock.calls.length).toBeGreaterThan(before);
 fireEvent.click(recovery);await screen.findByText('暂无记录。');expect(screen.queryByRole('button',{name:kind==='trash-project'?'恢复项目 项目A':'恢复聊天 A聊天'})).toBeNull();
});

test('data management is available in settings while the normal sidebar stays focused on navigation',async()=>{
 const api=setup();vi.spyOn(api,'conversations').mockResolvedValue({items:[]});render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});
 expect(screen.queryByRole('button',{name:'已归档'})).toBeNull();expect(screen.queryByRole('button',{name:'回收站'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'设置'}));fireEvent.click(screen.getByRole('tab',{name:'数据管理'}));await screen.findByRole('tab',{name:'已归档'});expect(screen.getByRole('tab',{name:'回收站'})).toBeVisible();
});

test('a successful project archive and restore update local state and catalog even when follow-up project reads fail',async()=>{
 const api=setup(),rows=projects.map(p=>({...p}));let failNextRead=false;
 vi.mocked(api.projects).mockImplementation(async()=>{if(failNextRead){failNextRead=false;throw new Error('offline');}return {items:rows.map(p=>({...p}))};});
 vi.spyOn(api,'conversations').mockResolvedValue({items:[]});vi.spyOn(api,'updateProject').mockImplementation(async(id,payload)=>{Object.assign(rows.find(p=>p.id===id)!,payload);failNextRead=true;return {...rows.find(p=>p.id===id)!};});
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});openData();await screen.findByText('暂无记录。');fireEvent.click(screen.getByLabelText('项目操作 项目A'));fireEvent.click(screen.getByRole('button',{name:'归档项目A'}));
 const recovery=await screen.findByRole('button',{name:'恢复项目 项目A'});expect(screen.queryByRole('button',{name:'项目A'})).toBeNull();expect(screen.getByRole('alert')).toHaveTextContent('刷新失败');expect(screen.getByRole('alert')).not.toHaveTextContent('操作失败');
 fireEvent.click(recovery);await screen.findByRole('button',{name:'项目A'});await screen.findByText('暂无记录。');expect(screen.getByRole('alert')).toHaveTextContent('刷新失败');
});
test('successful chat restore revalidates settings and preserves the returned chat when follow-up conversations read fails',async()=>{
 const api=setup(),value=chat('A旧聊天','a',true);let failNextRead=false;
 vi.spyOn(api,'conversations').mockImplementation(async(id)=>{if(id!=='a')return {items:[]};if(failNextRead){failNextRead=false;throw new Error('offline');}return {items:[{...value}]};});vi.spyOn(api,'updateConversation').mockImplementation(async()=>{value.archived=false;failNextRead=true;return {...value};});
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});openData();fireEvent.click(await screen.findByRole('button',{name:'恢复聊天 A旧聊天'}));await screen.findByRole('button',{name:'A旧聊天'});await screen.findByText('暂无记录。');expect(screen.getByRole('alert')).toHaveTextContent('刷新失败');expect(screen.getByRole('alert')).not.toHaveTextContent('操作失败');
});

test('project-menu creation selects the target project and expands its new chat',async()=>{
 const api=setup(),created=chat('B新聊天','b');let done=false;vi.spyOn(api,'conversations').mockImplementation(async(id)=>({items:id==='b'&&done?[created]:[]}));vi.spyOn(api,'createConversation').mockImplementation(async()=>{done=true;return created;});vi.spyOn(api,'messages').mockResolvedValue({items:[]});vi.spyOn(api,'events').mockImplementation(async function*(){});
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});fireEvent.click(screen.getByLabelText('项目操作 项目B'));fireEvent.click(screen.getByRole('button',{name:'在项目B中新建聊天'}));fireEvent.change(screen.getByLabelText('项目内聊天名称'),{target:{value:'B新聊天'}});fireEvent.click(screen.getByRole('button',{name:'创建聊天'}));await screen.findByRole('heading',{name:'B新聊天'});await waitFor(()=>expect(screen.getByRole('button',{name:'项目B'})).toHaveAttribute('aria-expanded','true'));expect(api.createConversation).toHaveBeenCalledWith('b','B新聊天');
});
test.each([false,true])('confirmed purge removes a trashed item from the open catalog, chat=%s',async(isChat)=>{
 const api=setup();let removed=false;vi.mocked(api.projects).mockImplementation(async()=>({items:removed&&!isChat?[]:[{...projects[0],deleted:!isChat}]}));vi.spyOn(api,'conversations').mockImplementation(async()=>({items:isChat&&!removed?[{...chat('已删聊天','a'),deleted:true}]:[]}));vi.spyOn(api,'purgeProject').mockImplementation(async()=>{removed=true;});vi.spyOn(api,'purgeConversation').mockImplementation(async()=>{removed=true;});
 render(<App api={api}/>);await screen.findByRole('button',{name:'设置'});openData(true);const label=isChat?'永久删除聊天 已删聊天':'永久删除项目 项目A';fireEvent.click(await screen.findByRole('button',{name:label}));fireEvent.click(screen.getByRole('button',{name:'确认永久删除'}));await screen.findByText('暂无记录。');expect(screen.queryByRole('button',{name:label})).toBeNull();
});
