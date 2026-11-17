import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { DataManagement, type CatalogData, type RestoreAction } from './DataManagement';
const projects=[{id:'p',title:'项目',archived:false}];
const conversations=[{id:'c',project_id:'p',title:'对话',archived:false,selected_profile_id:null}];
function setup({onLoadLibrary,onRestore=vi.fn()}: {onLoadLibrary:()=>Promise<CatalogData>;onRestore?:RestoreAction}) { return render(<DataManagement revision={0} load={onLoadLibrary} restore={onRestore}/>); }
it('archive and trash show project context and restore without reviving deleted children', async()=>{
 const onRestore=vi.fn().mockResolvedValue(undefined); const onLoadLibrary=vi.fn().mockResolvedValue({projects:[...projects,{id:'old',title:'旧项目',archived:true}],conversations:[{...conversations[0],archived:true},{...conversations[0],id:'deleted',title:'已删聊天',deleted:true}]});
 setup({onLoadLibrary,onRestore});
 await screen.findByText('项目：旧项目');expect(screen.getByText(/聊天：对话 · 所属项目：项目/)).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'恢复聊天 对话'}));await waitFor(()=>expect(onRestore).toHaveBeenCalledWith(expect.objectContaining({id:'c'}),true,false));
 fireEvent.click(screen.getByRole('tab',{name:'回收站'}));await screen.findByText(/已删聊天 · 所属项目/);expect(screen.queryByText('项目：旧项目')).toBeNull();
});
it('does not claim an empty archive while loading or failed, and clears error on retry',async()=>{
 let fail!:(e:Error)=>void;const load=vi.fn().mockImplementationOnce(()=>new Promise((_,reject)=>{fail=reject;})).mockResolvedValue({projects:[],conversations:[]});setup({onLoadLibrary:load});expect(screen.queryByText('暂无记录。')).toBeNull();expect(screen.getByRole('button',{name:'刷新列表'})).toBeDisabled();fail(new Error('offline'));await screen.findByRole('alert');expect(screen.queryByText('暂无记录。')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'刷新列表'}));await screen.findByText('暂无记录。');expect(screen.queryByRole('alert')).toBeNull();
});

it('does not reload for unrelated renders or a new callback identity',async()=>{
 const load=vi.fn().mockResolvedValue({projects:[],conversations:[]});const restore=vi.fn();const view=render(<DataManagement revision={0} load={()=>load()} restore={restore}/>);await screen.findByText('暂无记录。');view.rerender(<DataManagement revision={0} load={()=>load()} restore={restore}/>);expect(load).toHaveBeenCalledTimes(1);
});

it('keeps the newest catalog when an older read finishes after a revision change',async()=>{
 let finish!:(data:CatalogData)=>void;const load=vi.fn().mockImplementationOnce(()=>new Promise<CatalogData>(resolve=>{finish=resolve;})).mockResolvedValue({projects:[{id:'new',title:'最新',archived:true}],conversations:[]});const restore=vi.fn();const view=render(<DataManagement revision={0} load={load} restore={restore}/>);view.rerender(<DataManagement revision={1} load={load} restore={restore}/>);await screen.findByText('项目：最新');await act(async()=>{finish({projects:[{id:'old',title:'过期',archived:true}],conversations:[]});});expect(screen.queryByText('项目：过期')).toBeNull();expect(screen.getByText('项目：最新')).toBeVisible();
});

it('offers permanent deletion only in trash, with cancellation and retry after failure',async()=>{
 const item={id:'p',title:'回收项目',archived:false,deleted:true};const purge=vi.fn().mockRejectedValueOnce(new Error('删除失败')).mockResolvedValue(undefined);const load=vi.fn().mockResolvedValue({projects:[item],conversations:[]});render(<DataManagement revision={0} load={load} restore={vi.fn()} purge={purge}/>);expect(screen.queryByRole('button',{name:'永久删除项目 回收项目'})).toBeNull();fireEvent.click(screen.getByRole('tab',{name:'回收站'}));fireEvent.click(await screen.findByRole('button',{name:'永久删除项目 回收项目'}));expect(screen.getByRole('dialog')).toHaveTextContent('无法恢复');fireEvent.click(screen.getByRole('button',{name:'取消'}));expect(purge).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'永久删除项目 回收项目'}));fireEvent.click(screen.getByRole('button',{name:'确认永久删除'}));await screen.findByRole('alert');expect(screen.getByRole('dialog')).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'确认永久删除'}));await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());expect(purge).toHaveBeenLastCalledWith(item,false);
});
