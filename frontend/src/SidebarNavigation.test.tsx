import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { App } from './App';
import { ApiClient } from './api/client';
const projects=[{id:'a',title:'项目A',archived:false},{id:'b',title:'项目B',archived:false}];
const chat=(id:string,p:string,archived=false)=>({id,project_id:p,title:id,archived,selected_profile_id:null});
function setup(){localStorage.clear();const api=new ApiClient();vi.spyOn(api,'bootstrap').mockResolvedValue();vi.spyOn(api,'projects').mockResolvedValue({items:projects});vi.spyOn(api,'profiles').mockResolvedValue({items:[]});vi.spyOn(api,'knowledgeBases').mockResolvedValue({items:[]});vi.spyOn(api,'skillRoot').mockResolvedValue({root:'',configured:false});vi.spyOn(api,'skills').mockResolvedValue({items:[]});vi.spyOn(api,'mcpServers').mockResolvedValue({items:[]});vi.spyOn(api,'tools').mockResolvedValue({items:[]});return api;}
test('deleting inactive A does not discard in-flight B conversations',async()=>{
 const api=setup();let finish!:(value:unknown)=>void;vi.spyOn(api,'conversations').mockImplementation((id)=>id==='a'?Promise.resolve({items:[]}):new Promise(resolve=>{finish=resolve as never;}));vi.spyOn(api,'deleteProject').mockResolvedValue({...projects[0],deleted:true});
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});fireEvent.click(screen.getByRole('button',{name:'项目B'}));fireEvent.click(screen.getByLabelText('项目操作 项目A'));fireEvent.click(screen.getByRole('button',{name:'删除项目A'}));fireEvent.click(screen.getByRole('button',{name:'移入回收站'}));await screen.findByRole('status');await act(async()=>{finish({items:[chat('B聊天','b')]});});expect(screen.getByRole('button',{name:'B聊天'})).toBeVisible();
});
test('a late archived A restoration cannot replace B conversation list',async()=>{
 const api=setup();vi.spyOn(api,'conversations').mockImplementation(async(id)=>({items:id==='a'?[chat('A旧聊天','a',true)]:[chat('B聊天','b')]}));let finish!:(v:unknown)=>void;vi.spyOn(api,'updateConversation').mockImplementation(()=>new Promise(resolve=>{finish=resolve as never;}));
 render(<App api={api}/>);await screen.findByRole('button',{name:'项目A'});fireEvent.click(screen.getByRole('button',{name:'已归档'}));await screen.findByRole('button',{name:'恢复聊天 A旧聊天'});fireEvent.click(screen.getByRole('button',{name:'恢复聊天 A旧聊天'}));fireEvent.click(screen.getByRole('button',{name:'项目B'}));await screen.findByRole('button',{name:'B聊天'});await act(async()=>{finish(chat('A旧聊天','a'));});expect(screen.getByRole('button',{name:'B聊天'})).toBeVisible();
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
 render(<App api={api}/>);await screen.findByRole('button',{name:'A聊天'});fireEvent.click(screen.getByRole('button',{name:kind==='archive-chat'?'已归档':'回收站'}));await screen.findByText('暂无记录。');
 const before=reads.mock.calls.length;
 fireEvent.click(screen.getByLabelText(kind==='trash-project'?'项目操作 项目A':'聊天操作 A聊天'));
 if(kind==='archive-chat')fireEvent.click(screen.getByRole('button',{name:'归档A聊天'}));else{fireEvent.click(screen.getByRole('button',{name:kind==='trash-project'?'删除项目A':'删除A聊天'}));fireEvent.click(screen.getByRole('button',{name:'移入回收站'}));}
 const recovery=await screen.findByRole('button',{name:kind==='trash-project'?'恢复项目 项目A':'恢复聊天 A聊天'});expect(reads.mock.calls.length).toBeGreaterThan(before);
 fireEvent.click(recovery);await screen.findByText('暂无记录。');expect(screen.queryByRole('button',{name:kind==='trash-project'?'恢复项目 项目A':'恢复聊天 A聊天'})).toBeNull();
});
