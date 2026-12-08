import { expect, test, vi, afterEach } from 'vitest';
import { ApiClient } from './client';
afterEach(()=>vi.unstubAllGlobals());
test('all project and conversation pages remain reachable including old archived records', async()=>{
 const fetcher=vi.fn(async(input:string)=>{const url=new URL(input,'http://local');const last=url.searchParams.has('cursor');const chat=url.pathname.endsWith('conversations');return new Response(JSON.stringify({items:last?[{id:'old',archived:true,...(chat?{project_id:'p'}:{})}]:Array.from({length:100},(_,i)=>({id:String(i),archived:false})),next_cursor:last?null:'older/page'}),{status:200});});vi.stubGlobal('fetch',fetcher);
 const api=new ApiClient(); expect((await api.projects()).items).toHaveLength(101);expect((await api.conversations('p')).items.at(-1)?.id).toBe('old');expect(fetcher).toHaveBeenCalledTimes(4);
 expect(String(fetcher.mock.calls[1][0])).toContain('cursor=older%2Fpage');
});
