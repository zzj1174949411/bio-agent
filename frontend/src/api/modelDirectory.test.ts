import { expect, test, vi } from 'vitest';
import { ApiClient } from './client';
import { MODEL_DIRECTORY_EVENT } from './modelDirectoryEvents';
test('loads every model directory page and encodes opaque cursors',async()=>{
 const fetcher=vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({items:[{id:'a'}],next_cursor:'opaque+/='}))).mockResolvedValueOnce(new Response(JSON.stringify({items:[{id:'b'}],next_cursor:null})));
 vi.stubGlobal('fetch',fetcher);const result=await new ApiClient().profiles();expect(result.items.map(p=>p.id)).toEqual(['a','b']);expect(new URL(fetcher.mock.calls[1][0],'http://localhost').searchParams.get('cursor')).toBe('opaque+/=');
});
test('rejects repeating pagination cursors instead of silently returning a partial directory',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockImplementation(async()=>new Response(JSON.stringify({items:[],next_cursor:'repeat'}))));await expect(new ApiClient().profiles()).rejects.toThrow('MODEL_DIRECTORY_INVALID');
});
test('successful model mutations notify consumers without storing configuration or keys',async()=>{
 const listener=vi.fn();window.addEventListener(MODEL_DIRECTORY_EVENT,listener);vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({id:'p'}))));
 try {await new ApiClient().saveCredential('p','test-placeholder');expect(listener).toHaveBeenCalledTimes(1);expect(localStorage.getItem(MODEL_DIRECTORY_EVENT)).not.toContain('test-placeholder');}finally{window.removeEventListener(MODEL_DIRECTORY_EVENT,listener);}
});
