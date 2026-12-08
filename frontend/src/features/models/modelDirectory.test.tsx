import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { useModelDirectory } from './modelDirectory';
import { announceModelsChanged } from '../../api/modelDirectoryEvents';
const profile={id:'p',label:'共享模型',provider:'ollama',model:'qwen',base_url:'http://localhost:11434',credential_configured:false,revision:1};
function Consumer({api}:{api:ApiClient}) { const directory=useModelDirectory(api); return <><span>{directory.profiles.map(p=>p.label).join(',')}</span><span>{directory.error?'同步失败':'已同步'}</span><button onClick={()=>void directory.refresh()}>刷新</button></>; }
test('refreshes a shared directory on change and focus without retaining a removed model',async()=>{
 const api=new ApiClient();const list=vi.spyOn(api,'profiles').mockResolvedValue({items:[profile]});render(<Consumer api={api}/>);
 await screen.findByText('共享模型');list.mockResolvedValue({items:[{...profile,id:'p2',label:'中台新增'}]});
 act(()=>announceModelsChanged());await screen.findByText('中台新增');expect(screen.queryByText('共享模型')).toBeNull();
 list.mockResolvedValue({items:[]});fireEvent(window,new Event('focus'));await waitFor(()=>expect(screen.queryByText('中台新增')).toBeNull());
});
test('an old API response cannot overwrite a newly selected API directory',async()=>{
 const oldApi=new ApiClient(),newApi=new ApiClient();let finish!:(v:unknown)=>void;
 vi.spyOn(oldApi,'profiles').mockImplementation(()=>new Promise(resolve=>{finish=resolve as never;}));
 vi.spyOn(newApi,'profiles').mockResolvedValue({items:[{...profile,label:'新目录'}]});
 const view=render(<Consumer api={oldApi}/>);view.rerender(<Consumer api={newApi}/>);await screen.findByText('新目录');
 await act(async()=>{finish({items:[profile]});});expect(screen.queryByText('共享模型')).toBeNull();
});
test('offline refresh retains the previous directory and marks the failure',async()=>{
 const api=new ApiClient();const list=vi.spyOn(api,'profiles').mockResolvedValue({items:[profile]});render(<Consumer api={api}/>);await screen.findByText('共享模型');
 list.mockRejectedValue(new Error('private-provider-error'));fireEvent.click(screen.getByRole('button',{name:'刷新'}));await screen.findByText('同步失败');expect(screen.getByText('共享模型')).toBeVisible();expect(screen.queryByText('private-provider-error')).toBeNull();
});
test('hidden pages skip polling but accept explicit directory change notifications',async()=>{
 vi.useFakeTimers();const api=new ApiClient();const list=vi.spyOn(api,'profiles').mockResolvedValue({items:[profile]});const visibility=vi.spyOn(document,'visibilityState','get').mockReturnValue('visible');
 const view=render(<Consumer api={api}/>);
 try {await act(async()=>{});visibility.mockReturnValue('hidden');await act(async()=>{await vi.advanceTimersByTimeAsync(60000);});expect(list).toHaveBeenCalledTimes(1);act(()=>announceModelsChanged());await act(async()=>{});expect(list).toHaveBeenCalledTimes(2);visibility.mockReturnValue('visible');fireEvent(window,new Event('focus'));await act(async()=>{});expect(list).toHaveBeenCalledTimes(3);}finally{view.unmount();visibility.mockRestore();vi.useRealTimers();}
});
test('opening the compatibility editor before the first load finishes still loads its directory',async()=>{
 const api=new ApiClient();let finish!:(v:unknown)=>void;
 vi.spyOn(api,'profiles').mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve as never;})).mockResolvedValue({items:[profile]});
 function Editor({enabled}:{enabled:boolean}){const directory=useModelDirectory(api,enabled);return <span>{directory.profiles.map(p=>p.label).join(',')}</span>;}
 const view=render(<Editor enabled/>);view.rerender(<Editor enabled={false}/>);
 await screen.findByText('共享模型');await act(async()=>{finish({items:[]});});expect(screen.getByText('共享模型')).toBeVisible();
});
