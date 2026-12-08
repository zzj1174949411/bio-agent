import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient, ApiError } from '../../api/client';
import { ArticleNotes } from './ArticleNotes';

test('personal notes render escaped text and retain drafts on stale revision',async()=>{
 const api=new ApiClient(); const note={id:'n',document_id:'a',base_id:'b',kind:'personal' as const,body:'<script>alert(1)</script>',revision:1,created_at:'now',updated_at:'now'};
 vi.spyOn(api,'articleNotes').mockResolvedValue({items:[note],total:1,limit:50,offset:0});
 vi.spyOn(api,'updateArticleNote').mockRejectedValue(new ApiError('REVISION_CONFLICT',409));
 const create=vi.spyOn(api,'createArticleNote').mockRejectedValue(new Error('offline'));
 render(<ArticleNotes api={api} documentId='a'/>);
 await screen.findByText(note.body,{selector:"p"});expect(document.querySelector('script')).toBeNull();
 fireEvent.change(screen.getByLabelText('编辑个人笔记'),{target:{value:'unsaved'}});
 fireEvent.click(screen.getByText('保存笔记'));await screen.findByText(/REVISION_CONFLICT/);
 expect(screen.getByLabelText('编辑个人笔记')).toHaveValue('unsaved');
 fireEvent.change(screen.getByLabelText('新个人笔记'),{target:{value:'draft'}});
 fireEvent.click(screen.getByText('添加个人笔记'));await waitFor(()=>expect(create).toHaveBeenCalledWith('a','draft'));
 expect(screen.getByLabelText('新个人笔记')).toHaveValue('draft');
});


test('refreshing and saving another note keep dirty text and its expected revision',async()=>{
 const api=new ApiClient();const a={id:'a',document_id:'d',base_id:'b',kind:'personal' as const,body:'A',revision:1,created_at:'now',updated_at:'now'};const b={...a,id:'b',body:'B'};
 const list=vi.spyOn(api,'articleNotes').mockImplementation(async()=>({items:[{...a},{...b}],total:2,limit:50,offset:0}));
 const update=vi.spyOn(api,'updateArticleNote').mockResolvedValue({...b,body:'B saved',revision:2});
 render(<ArticleNotes api={api} documentId='d'/>);
 await screen.findByText('A',{selector:'p'});
 fireEvent.change(screen.getAllByLabelText('编辑个人笔记')[0],{target:{value:'A unsaved'}});
 fireEvent.change(screen.getAllByLabelText('编辑个人笔记')[1],{target:{value:'B saved'}});
 fireEvent.click(screen.getAllByText('保存笔记')[1]);
 await waitFor(()=>expect(list).toHaveBeenCalledTimes(2));
 expect(screen.getAllByLabelText('编辑个人笔记')[0]).toHaveValue('A unsaved');
 list.mockResolvedValue({items:[{...a,body:'A external',revision:2},b],total:2,limit:50,offset:0});
 fireEvent.click(screen.getByText('重新读取笔记'));
 await screen.findByText('A external',{selector:'p'});
 expect(screen.getAllByLabelText('编辑个人笔记')[0]).toHaveValue('A unsaved');
 fireEvent.click(screen.getAllByText('保存笔记')[0]);
 await waitFor(()=>expect(update).toHaveBeenLastCalledWith('d','a','A unsaved',1));
});
