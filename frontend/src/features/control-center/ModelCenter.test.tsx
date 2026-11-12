import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { ModelCenter } from './ModelCenter';
import { announceModelsChanged } from '../../api/modelDirectoryEvents';
const profile={id:'shared',label:'统一模型',provider:'ollama',model:'qwen',base_url:'http://localhost:11434',credential_configured:false,revision:1};
function api(){const api=new ApiClient();vi.spyOn(api,'bootstrap').mockResolvedValue();vi.spyOn(api,'profiles').mockResolvedValue({items:[profile]});return api;}
test('manages the shared model directory with credential-free projections and explicit probes',async()=>{
 const client=api();const create=vi.spyOn(client,'saveProfile').mockResolvedValue({...profile,id:'new',label:'新模型'});const probe=vi.spyOn(client,'probeProfile').mockResolvedValue({ok:true});
 render(<ModelCenter api={client}/>);await screen.findByRole('button',{name:'编辑 统一模型'});expect(probe).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('名称'),{target:{value:'新模型'}});fireEvent.change(screen.getByLabelText('接口协议'),{target:{value:'ollama'}});fireEvent.change(screen.getByLabelText('模型'),{target:{value:'qwen'}});fireEvent.change(screen.getByLabelText('API Base URL'),{target:{value:'http://localhost:11434'}});
 fireEvent.click(screen.getByRole('button',{name:'保存模型'}));await waitFor(()=>expect(create).toHaveBeenCalled());expect(create.mock.calls[0][0]).not.toHaveProperty('apiKey');expect(create.mock.calls[0][0]).not.toHaveProperty('key');
});
test('external catalog refresh preserves an editing draft and submits its original revision',async()=>{
 const client=api();const update=vi.spyOn(client,'updateProfile').mockResolvedValue({...profile,revision:3});render(<ModelCenter api={client}/>);
 fireEvent.click(await screen.findByRole('button',{name:'编辑 统一模型'}));fireEvent.change(screen.getByLabelText('名称'),{target:{value:'我的草稿'}});
 vi.mocked(client.profiles).mockResolvedValue({items:[{...profile,label:'其他页面更新',revision:2}]});act(()=>announceModelsChanged());await screen.findByRole('button',{name:'编辑 其他页面更新'});
 expect(screen.getByLabelText('名称')).toHaveValue('我的草稿');fireEvent.click(screen.getByRole('button',{name:'更新模型'}));await waitFor(()=>expect(update).toHaveBeenCalledWith('shared',1,expect.objectContaining({label:'我的草稿'})));
});
test('a credential-save failure keeps the created profile selected for retry',async()=>{
 const client=api();const create=vi.spyOn(client,'saveProfile').mockResolvedValue({...profile,id:'created',provider:'deepseek',label:'待配凭据'});vi.spyOn(client,'saveCredential').mockRejectedValue(new Error('private-key'));
 render(<ModelCenter api={client}/>);await screen.findByRole('button',{name:'编辑 统一模型'});
 fireEvent.change(screen.getByLabelText('模型'),{target:{value:'model'}});fireEvent.change(screen.getByLabelText('API Base URL'),{target:{value:'https://api.example.test'}});fireEvent.change(screen.getByLabelText('API Key'),{target:{value:'test-placeholder'}});
 fireEvent.click(screen.getByRole('button',{name:'保存模型'}));await screen.findByRole('alert');expect(screen.getByRole('button',{name:'更新模型'})).toBeVisible();expect(screen.getByLabelText('API Key')).toHaveValue('');expect(create).toHaveBeenCalledTimes(1);expect(screen.queryByText('private-key')).toBeNull();
});
test('distinguishes an unavailable credential store from an unconfigured model',async()=>{
 const client=api();vi.mocked(client.profiles).mockResolvedValue({items:[{...profile,provider:'deepseek',credential_error:'SECRET_STORE_UNAVAILABLE'}]});render(<ModelCenter api={client}/>);await screen.findByText('凭据库不可用');
});
