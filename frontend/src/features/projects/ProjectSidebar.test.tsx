import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { ProjectSidebar } from './ProjectSidebar';
const projects = [{id:'p',title:'项目',archived:false}];
const conversations = [{id:'c',project_id:'p',title:'对话',archived:false,selected_profile_id:null}];
function setup(extra = {}) { return render(<ProjectSidebar projects={projects} conversations={conversations} activeProjectId="p" onProject={vi.fn()} onConversation={vi.fn()} {...extra}/>); }
it('closes outside, Escape and other menus; preserves editing inside', () => {
 setup(); fireEvent.click(screen.getByLabelText('项目操作 项目'));
 fireEvent.change(screen.getByLabelText('项目名称 项目'),{target:{value:'改名'}}); expect(screen.getByLabelText('项目名称 项目')).toHaveValue('改名');
 fireEvent.click(screen.getByLabelText('聊天操作 对话')); expect(screen.queryByLabelText('项目名称 项目')).toBeNull();
 fireEvent.keyDown(document,{key:'Escape'}); expect(screen.queryByLabelText('对话名称 对话')).toBeNull(); expect(screen.getByLabelText('聊天操作 对话')).toHaveFocus();
 fireEvent.click(screen.getByLabelText('项目操作 项目')); fireEvent.pointerDown(document.body); expect(screen.queryByLabelText('项目名称 项目')).toBeNull();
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

it('archive and trash show project context and restore without reviving deleted children', async()=>{
 const onRestore=vi.fn().mockResolvedValue(undefined); const onLoadLibrary=vi.fn().mockResolvedValue({projects:[...projects,{id:'old',title:'旧项目',archived:true}],conversations:[{...conversations[0],archived:true},{...conversations[0],id:'deleted',title:'已删聊天',deleted:true}]});
 setup({onLoadLibrary,onRestore});fireEvent.click(screen.getByRole('button',{name:'已归档'}));
 await screen.findByText('项目：旧项目');expect(screen.getByText(/聊天：对话 · 所属项目：项目/)).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'恢复聊天 对话'}));await waitFor(()=>expect(onRestore).toHaveBeenCalledWith(expect.objectContaining({id:'c'}),true,false));
 fireEvent.click(screen.getByRole('button',{name:'回收站'}));await screen.findByText(/已删聊天 · 所属项目/);expect(screen.queryByText('项目：旧项目')).toBeNull();
});
it('rename failure retains edit, successful retry closes and reports only one mutation', async()=>{
 const onRenameProject=vi.fn().mockRejectedValueOnce(new Error('保存失败')).mockResolvedValue(undefined);setup({onRenameProject});fireEvent.click(screen.getByLabelText('项目操作 项目'));fireEvent.change(screen.getByLabelText('项目名称 项目'),{target:{value:'改名'}});fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));await screen.findByRole('alert');expect(screen.getByLabelText('项目名称 项目')).toHaveValue('改名');fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));await waitFor(()=>expect(screen.queryByLabelText('项目名称 项目')).toBeNull());expect(onRenameProject).toHaveBeenLastCalledWith('p','改名');
});
it('late menu success cannot close another opened menu',async()=>{
 let finish!:()=>void;setup({onRenameProject:()=>new Promise<void>(resolve=>{finish=resolve;})});fireEvent.click(screen.getByLabelText('项目操作 项目'));fireEvent.click(screen.getByRole('button',{name:'重命名项目'}));fireEvent.click(screen.getByLabelText('聊天操作 对话'));finish();await waitFor(()=>expect(screen.getByLabelText('对话名称 对话')).toBeVisible());
});


it('keeps only the loaded project expanded after switching projects',()=>{
 const props={projects:[...projects,{id:'b',title:'项目B',archived:false}],onProject:vi.fn(),onConversation:vi.fn()};
 const view=render(<ProjectSidebar {...props} activeProjectId="p" conversations={conversations}/>);
 view.rerender(<ProjectSidebar {...props} activeProjectId="b" conversations={[]}/>);
 expect(screen.getByRole('button',{name:'项目'})).toHaveAttribute('aria-expanded','false');
 fireEvent.click(screen.getByRole('button',{name:'项目B'}));expect(screen.getByRole('button',{name:'项目B'})).toHaveAttribute('aria-expanded','false');
});

it('does not claim an empty archive while loading or failed, and clears error on retry',async()=>{
 let fail!:(e:Error)=>void;const load=vi.fn().mockImplementationOnce(()=>new Promise((_,reject)=>{fail=reject;})).mockResolvedValue({projects:[],conversations:[]});setup({onLoadLibrary:load});fireEvent.click(screen.getByRole('button',{name:'已归档'}));expect(screen.queryByText('暂无记录。')).toBeNull();expect(screen.getByRole('button',{name:'刷新列表'})).toBeDisabled();fail(new Error('offline'));await screen.findByRole('alert');expect(screen.queryByText('暂无记录。')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'刷新列表'}));await screen.findByText('暂无记录。');expect(screen.queryByRole('alert')).toBeNull();
});

it('does not reload an open catalog for unrelated renders or a new callback identity',async()=>{
 const load=vi.fn().mockResolvedValue({projects:[],conversations:[]});const props={projects,conversations,activeProjectId:'p',onProject:vi.fn(),onConversation:vi.fn()};const view=render(<ProjectSidebar {...props} onLoadLibrary={()=>load()}/>);fireEvent.click(screen.getByRole('button',{name:'已归档'}));await screen.findByText('暂无记录。');view.rerender(<ProjectSidebar {...props} onLoadLibrary={()=>load()}/>);fireEvent.click(screen.getByLabelText('项目操作 项目'));fireEvent.change(screen.getByLabelText('项目名称 项目'),{target:{value:'编辑中的名称'}});expect(load).toHaveBeenCalledTimes(1);
});
