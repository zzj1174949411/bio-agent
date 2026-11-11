import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { ArticleLibrary } from './ArticleLibrary';

test('filters remain scoped and late library responses are ignored',async()=>{
 const api=new ApiClient();let finish!: (v:unknown)=>void;
 const list=vi.spyOn(api,'articles').mockImplementation((base)=>base==='a'?new Promise(resolve=>{finish=resolve as (v:unknown)=>void;}):Promise.resolve({items:[],total:0,limit:50,offset:0}));
 const {rerender}=render(<ArticleLibrary api={api} baseId='a'/>);
 rerender(<ArticleLibrary api={api} baseId='b'/>);
 await screen.findByText('找到 0 篇文章');
 finish({items:[{id:'old',filename:'old.pdf',metadata:{title:'old'}}],total:1,limit:50,offset:0});
 await waitFor(()=>expect(screen.queryByText('old')).toBeNull());
 fireEvent.change(screen.getByLabelText('搜索文章'),{target:{value:'RNA'}});
 fireEvent.change(screen.getByLabelText('筛选标签（逗号分隔）'),{target:{value:'A,B'}});
 fireEvent.click(screen.getByLabelText('仅收藏'));
 await waitFor(()=>{const call=list.mock.calls.at(-1)!;expect(call[0]).toBe('b');expect(call[1].getAll('tags')).toEqual(['A','B']);expect(call[1].get('favorite')).toBe('true');});
});
