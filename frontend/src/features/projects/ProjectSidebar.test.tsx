import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ProjectSidebar } from './ProjectSidebar';
const projects = [{id:'p',title:'项目',archived:false}];
const conversations = [{id:'c',project_id:'p',title:'对话',archived:false,selected_profile_id:null}];
function setup(extra = {}) { return render(<ProjectSidebar projects={projects} conversations={conversations} activeProjectId="p" onProject={vi.fn()} onConversation={vi.fn()} {...extra}/>); }
it('closes outside, Escape and other menus; preserves editing inside', () => {
 setup(); fireEvent.click(screen.getByLabelText('项目操作 项目'));
 fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));fireEvent.change(screen.getByLabelText('项目名称 项目'),{target:{value:'改名'}}); expect(screen.getByLabelText('项目名称 项目')).toHaveValue('改名');
 fireEvent.click(screen.getByLabelText('聊天操作 对话'));fireEvent.click(screen.getByRole('button',{name:'重命名对话'})); expect(screen.queryByLabelText('项目名称 项目')).toBeNull();
 fireEvent.keyDown(document,{key:'Escape'}); expect(screen.queryByLabelText('对话名称 对话')).toBeNull(); expect(screen.getByLabelText('聊天操作 对话')).toHaveFocus();
 fireEvent.click(screen.getByLabelText('项目操作 项目')); expect(screen.getByRole('button',{name:'归档项目'})).toBeVisible();fireEvent.pointerDown(document.body); expect(screen.queryByRole('button',{name:'归档项目'})).toBeNull();
});
it('collapses selected project without navigating', () => {
 const onProject=vi.fn(); setup({onProject}); fireEvent.click(screen.getByRole('button',{name:'项目'}));
 expect(screen.queryByRole('button',{name:'对话'})).toBeNull(); expect(screen.getByRole('button',{name:'项目'})).toHaveAttribute('aria-expanded','false'); expect(onProject).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'项目'})); expect(screen.getByRole('button',{name:'对话'})).toBeVisible();
});
it('preserves failure input and closes after retry, suppressing duplicates', async () => {
 let reject!: (error:Error)=>void; const onCreateProject=vi.fn().mockImplementationOnce(()=>new Promise((_,r)=>{reject=r;})).mockResolvedValue(undefined);
 setup({onCreateProject}); fireEvent.click(screen.getByLabelText('新建项目')); fireEvent.change(screen.getByLabelText('新项目名称'),{target:{value:'新项目'}});
 fireEvent.submit(screen.getByLabelText('新项目名称').closest('form')!); fireEvent.submit(screen.getByLabelText('新项目名称').closest('form')!); expect(onCreateProject).toHaveBeenCalledTimes(1); reject(new Error('保存失败'));
 await screen.findByRole('alert'); expect(screen.getByLabelText('新项目名称')).toHaveValue('新项目'); fireEvent.submit(screen.getByLabelText('新项目名称').closest('form')!);
 await waitFor(()=>expect(screen.queryByLabelText('新项目名称')).toBeNull());
});
it('confirms cancellable deletion', async () => {
 const onDeleteProject=vi.fn(); setup({onDeleteProject}); fireEvent.click(screen.getByLabelText('项目操作 项目')); fireEvent.click(screen.getByRole('button',{name:'删除项目'})); expect(screen.getByRole('dialog')).toHaveTextContent('回收站');
 fireEvent.click(screen.getByRole('button',{name:'取消'})); expect(onDeleteProject).not.toHaveBeenCalled(); fireEvent.click(screen.getByRole('button',{name:'删除项目'})); fireEvent.click(screen.getByRole('button',{name:'移入回收站'})); await waitFor(()=>expect(onDeleteProject).toHaveBeenCalledWith('p'));
});

it('rename failure retains edit, successful retry closes and reports only one mutation', async()=>{
 const onRenameProject=vi.fn().mockRejectedValueOnce(new Error('保存失败')).mockResolvedValue(undefined);setup({onRenameProject});fireEvent.click(screen.getByLabelText('项目操作 项目'));fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));fireEvent.change(screen.getByLabelText('项目名称 项目'),{target:{value:'改名'}});fireEvent.click(screen.getByRole('button',{name:'保存项目'}));await screen.findByRole('alert');expect(screen.getByLabelText('项目名称 项目')).toHaveValue('改名');fireEvent.click(screen.getByRole('button',{name:'保存项目'}));await waitFor(()=>expect(screen.queryByLabelText('项目名称 项目')).toBeNull());expect(onRenameProject).toHaveBeenLastCalledWith('p','改名');
});
it('late menu success cannot close another opened menu',async()=>{
 let finish!:()=>void;setup({onRenameProject:()=>new Promise<void>(resolve=>{finish=resolve;})});fireEvent.click(screen.getByLabelText('项目操作 项目'));fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));fireEvent.click(screen.getByRole('button',{name:'保存项目'}));fireEvent.click(screen.getByLabelText('聊天操作 对话'));fireEvent.click(screen.getByRole('button',{name:'重命名对话'}));finish();await waitFor(()=>expect(screen.getByLabelText('对话名称 对话')).toBeVisible());
});


it('keeps only the loaded project expanded after switching projects',()=>{
 const props={projects:[...projects,{id:'b',title:'项目B',archived:false}],onProject:vi.fn(),onConversation:vi.fn()};
 const view=render(<ProjectSidebar {...props} activeProjectId="p" conversations={conversations}/>);
 view.rerender(<ProjectSidebar {...props} activeProjectId="b" conversations={[]}/>);
 expect(screen.getByRole('button',{name:'项目'})).toHaveAttribute('aria-expanded','false');
 fireEvent.click(screen.getByRole('button',{name:'项目B'}));expect(screen.getByRole('button',{name:'项目B'})).toHaveAttribute('aria-expanded','false');
});

it('keeps full long titles accessible while navigation can truncate them visually',()=>{
 const title='很长的研究项目标题'.repeat(12);render(<ProjectSidebar projects={[{id:'long',title,archived:false}]} activeProjectId="long" conversations={[]} onProject={vi.fn()} onConversation={vi.fn()}/>);expect(screen.getByRole('button',{name:title})).toHaveAttribute('title',title);
});

it('creates a chat in the project whose menu was opened, even when another project is active',async()=>{
 const create=vi.fn().mockResolvedValue(undefined);render(<ProjectSidebar projects={[...projects,{id:'other',title:'另一个项目',archived:false}]} conversations={conversations} activeProjectId="p" onProject={vi.fn()} onConversation={vi.fn()} onCreateConversation={create}/>);
 fireEvent.click(screen.getByLabelText('项目操作 另一个项目'));fireEvent.click(screen.getByRole('button',{name:'在另一个项目中新建聊天'}));fireEvent.change(screen.getByLabelText('项目内聊天名称'),{target:{value:'项目内对话'}});fireEvent.click(screen.getByRole('button',{name:'创建聊天'}));await waitFor(()=>expect(create).toHaveBeenCalledWith('other','项目内对话'));await waitFor(()=>expect(screen.queryByLabelText('项目内聊天名称')).toBeNull());
});

it('allows creating a new chat even when no projects exist yet',async()=>{
 const create=vi.fn().mockResolvedValue(undefined);render(<ProjectSidebar projects={[]} conversations={[]} onProject={vi.fn()} onConversation={vi.fn()} onCreateConversation={create}/>);
 fireEvent.click(screen.getByLabelText('新建聊天'));fireEvent.change(screen.getByLabelText('新对话名称'),{target:{value:'首次科研对话'}});fireEvent.click(screen.getByRole('button',{name:'创建对话'}));await waitFor(()=>expect(create).toHaveBeenCalledWith('','首次科研对话'));
});
