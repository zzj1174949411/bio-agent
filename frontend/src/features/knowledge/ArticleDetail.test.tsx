import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient, ApiError } from '../../api/client';
import type { ArticleMetadata } from '../../api/articles';
import { ArticleDetail } from './ArticleDetail';

const metadata: ArticleMetadata = { title: null, authors: [], doi: null, year: null, tags: [], reading_status: 'unread' as const, favorite: false, revision: 0, updated_at: null };

test('normalizes server edits and keeps unsaved draft on conflict', async () => {
  const api = new ApiClient();
  vi.spyOn(api, 'articleMetadata').mockResolvedValue(metadata);
  vi.spyOn(api, 'articleNotes').mockResolvedValue({items:[],total:0,limit:50,offset:0});
  const save = vi.spyOn(api, 'saveArticleMetadata').mockRejectedValueOnce(new ApiError('REVISION_CONFLICT',409)).mockResolvedValue({...metadata,title:'Normalized',revision:2});
  render(<ArticleDetail api={api} documentId='a' filename='a.pdf' onSaved={() => {}} />);
  await screen.findByLabelText('文章标题');
  fireEvent.change(screen.getByLabelText('文章标题'), {target:{value:'draft'}});
  fireEvent.change(screen.getByLabelText('作者（每行一位）'), {target:{value:'A\nB'}});
  fireEvent.change(screen.getByLabelText('标签（逗号分隔）'), {target:{value:'RNA,rna'}});
  fireEvent.click(screen.getByRole('button',{name:'保存文章信息'}));
  await screen.findByText(/REVISION_CONFLICT/);
  expect(screen.getByLabelText('文章标题')).toHaveValue('draft');
  expect(save.mock.calls[0][1]).toMatchObject({authors:['A','B'], tags:['RNA','rna'],expected_revision:0});
  fireEvent.click(screen.getByRole('button',{name:'保存文章信息'}));
  await waitFor(() => expect(screen.getByLabelText('文章标题')).toHaveValue('Normalized'));
});

test('late article read cannot overwrite new article, and read failures are visible', async () => {
  const api = new ApiClient(); let finish!: (m: typeof metadata) => void;
  vi.spyOn(api,'articleMetadata').mockImplementation(id => id === 'a' ? new Promise(resolve => {finish=resolve;}) : Promise.resolve({...metadata,title:'B'}));
  vi.spyOn(api,'articleNotes').mockResolvedValue({items:[],total:0,limit:50,offset:0});
  const {rerender} = render(<ArticleDetail api={api} documentId='a' filename='a.pdf' onSaved={() => {}} />);
  rerender(<ArticleDetail api={api} documentId='b' filename='b.pdf' onSaved={() => {}} />);
  await waitFor(() => expect(screen.getByLabelText('文章标题')).toHaveValue('B'));
  finish({...metadata,title:'old'});
  await waitFor(() => expect(screen.getByLabelText('文章标题')).toHaveValue('B'));
  vi.mocked(api.articleMetadata).mockRejectedValue(new Error('offline'));
  rerender(<ArticleDetail api={api} documentId='c' filename='c.pdf' onSaved={() => {}} />);
  await screen.findByText(/文章信息读取失败/);
});


test('saving metadata locks fields until the response returns',async()=>{
 const api=new ApiClient();vi.spyOn(api,'articleMetadata').mockResolvedValue(metadata);
 vi.spyOn(api,'articleNotes').mockResolvedValue({items:[],total:0,limit:50,offset:0});
 let finish!: (value:ArticleMetadata)=>void;
 vi.spyOn(api,'saveArticleMetadata').mockImplementation(()=>new Promise(resolve=>{finish=resolve;}));
 render(<ArticleDetail api={api} documentId='a' filename='a.pdf' onSaved={()=>{}}/>);
 await screen.findByLabelText('文章标题');
 fireEvent.click(screen.getByText('保存文章信息'));
 expect(screen.getByLabelText('文章标题')).toBeDisabled();
 expect(screen.getByLabelText('作者（每行一位）')).toBeDisabled();
 finish({...metadata,revision:1});await waitFor(()=>expect(screen.getByLabelText('文章标题')).toBeEnabled());
});
