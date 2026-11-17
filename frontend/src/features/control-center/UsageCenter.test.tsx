import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { UsageCenter } from './UsageCenter';

const empty={items:[],total:0,collection_started_at:null,summary:{calls:0,input_tokens:null,output_tokens:null,total_tokens:null,unknown_usage:0,unknown_cost:0,costs:{},sdk_retry_calls:0}};
function setup(){const api=new ApiClient();vi.spyOn(api,'bootstrap').mockResolvedValue();vi.spyOn(api,'profiles').mockResolvedValue({items:[]});vi.spyOn(api,'usage').mockResolvedValue(empty);vi.spyOn(api,'prices').mockResolvedValue({items:[]});return api;}
test('empty history never claims zero tokens or zero cost and filters reach API',async()=>{
 const api=setup();render(<UsageCenter api={api}/>);await screen.findByText('尚无采集记录');expect(screen.getByText('未知，不代表免费')).toBeVisible();
 fireEvent.change(screen.getByLabelText('调用来源'),{target:{value:'rag_ask'}});await waitFor(()=>expect(api.usage).toHaveBeenLastCalledWith(expect.stringContaining('source=rag_ask'),expect.any(AbortSignal)));
});
test('known subtotals distinguish unknown rows and currencies',async()=>{
 const api=setup();vi.mocked(api.usage).mockResolvedValue({...empty,total:3,summary:{...empty.summary,calls:3,total_tokens:120,unknown_usage:1,unknown_cost:1,costs:{CNY:'0.1',USD:'0.2'}}});render(<UsageCenter api={api}/>);
 expect(await screen.findByText('CNY 0.1')).toBeVisible();expect(screen.getByText('USD 0.2')).toBeVisible();expect(screen.getByText(/1 次调用用量未知/)).toBeVisible();
});
test('price failure keeps input and requires an explicit save',async()=>{
 const api=setup();vi.mocked(api.profiles).mockResolvedValue({items:[{id:'p',label:'模型',provider:'ollama',model:'m',base_url:'http://localhost',credential_configured:false,revision:1}]});const save=vi.spyOn(api,'savePrice').mockRejectedValue(new Error('private'));
 render(<UsageCenter api={api}/>);await within(screen.getByLabelText('计价模型')).findByRole('option',{name:'模型 · m'});fireEvent.change(screen.getByLabelText('计价模型'),{target:{value:'p'}});fireEvent.change(screen.getByLabelText('输入单价'),{target:{value:'2'}});fireEvent.change(screen.getByLabelText('输出单价'),{target:{value:'3'}});expect(save).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'保存价格版本'}));await screen.findByText(/价格保存失败/);expect(screen.getByLabelText('输入单价')).toHaveValue('2');expect(screen.queryByText('private')).toBeNull();
});
