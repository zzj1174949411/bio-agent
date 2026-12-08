import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { KnowledgeOperations } from './KnowledgeOperations';

const document = {
  id:'b8b439c9-c576-4f87-ae41-69e0810c38c9', base_id:'base', filename:'<script>paper.pdf',
  source_sha256:'a'.repeat(64), status:'READY', created_at:'2026-11-12T00:00:00Z',
  current_revision:'parse-one', published_revision:'parse-one', parser_version:'fixture-v1',
  parse_job_id:'parse-job', parse_status:'PARSED', parse_stage:'parsed', parse_error:null,
  index_revision:'index-one', index_model:'fixture:model', index_dimension:3, index_record_matches:true,
  index_job:{id:'index-job', status:'FAILED', error_code:'INDEX_INTERRUPTED', model_identity:'fixture:model', updated_at:'2026-11-12T00:01:00Z'}, issues:[],
};
const snapshot = { observed_at:'2026-11-12T00:02:00Z', bases:[{id:'base',name:'Papers',total:30,status_counts:{READY:30}}], bases_truncated:false, scope_total:30,status_counts:{READY:30},filtered_total:30,limit:25,offset:0,items:[document] };
const apiFor = (load = vi.fn().mockResolvedValue(snapshot)) => ({ controlKnowledge:load } as unknown as ApiClient);

test('shows version details and controlled original link with escaped filename', async () => {
  render(<KnowledgeOperations api={apiFor()} />);
  fireEvent.click(await screen.findByRole('button', {name:'查看资料 <script>paper.pdf'}));
  expect(screen.getByLabelText('资料版本详情').textContent).toContain('fixture-v1');
  expect(screen.getByLabelText('资料版本详情').textContent).toContain('INDEX_INTERRUPTED');
  expect(screen.getByRole('link',{name:'打开原始 PDF'}).getAttribute('href')).toBe(`/api/v1/knowledge/documents/${document.id}/pdf`);
  expect(window.document.querySelector('.knowledge-operations script')).toBeNull();
});

test('filters reset paging and failure filter is sent to server', async () => {
  const load = vi.fn().mockImplementation((query:URLSearchParams) => Promise.resolve({...snapshot,offset:Number(query.get('offset'))}));
  render(<KnowledgeOperations api={apiFor(load)} />);
  await screen.findByRole('button',{name:'查看资料 <script>paper.pdf'});
  fireEvent.click(screen.getByRole('button',{name:'下一页资料'}));
  await waitFor(()=>expect(load.mock.calls.at(-1)?.[0].get('offset')).toBe('25'));
  fireEvent.click(screen.getByLabelText('仅失败记录'));
  await waitFor(()=>expect(load.mock.calls.at(-1)?.[0].get('failed_only')).toBe('true'));
  expect(load.mock.calls.at(-1)?.[0].get('offset')).toBe('0');
  fireEvent.change(screen.getByLabelText('资料状态'),{target:{value:'PARSED'}});
  await waitFor(()=>expect(load.mock.calls.at(-1)?.[0].get('status')).toBe('PARSED'));
});

test('failed refresh keeps history but removes detail and original access', async () => {
  const load = vi.fn().mockResolvedValueOnce(snapshot).mockRejectedValue(new Error('private-key'));
  render(<KnowledgeOperations api={apiFor(load)} />);
  fireEvent.click(await screen.findByRole('button',{name:'查看资料 <script>paper.pdf'}));
  await waitFor(()=>expect(screen.getByRole('button',{name:'刷新知识库'}).hasAttribute('disabled')).toBe(false));
  fireEvent.click(screen.getByRole('button',{name:'刷新知识库'}));
  expect(await screen.findByRole('alert')).toHaveProperty('textContent','连接中断，以下为历史快照；资料详情已关闭。');
  expect(screen.queryByRole('link',{name:'打开原始 PDF'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'查看资料 <script>paper.pdf'}));
  expect(screen.queryByLabelText('资料版本详情')).toBeNull();
});

test('late filtered response and deleted selection cannot restore original links', async () => {
  let finish!:(value:typeof snapshot)=>void;
  const load=vi.fn().mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;})).mockResolvedValue({...snapshot,items:[],filtered_total:0});
  render(<KnowledgeOperations api={apiFor(load)} />);
  fireEvent.change(screen.getByLabelText('资料状态'),{target:{value:'FAILED'}});
  expect(await screen.findByText('没有符合筛选条件的资料。')).toBeTruthy();
  await act(async()=>{finish(snapshot);});
  expect(screen.queryByRole('button',{name:'查看资料 <script>paper.pdf'})).toBeNull();
});

test('refresh removes selected document when source no longer returns it', async () => {
  const load=vi.fn().mockResolvedValueOnce(snapshot).mockResolvedValue({...snapshot,items:[],filtered_total:0});
  render(<KnowledgeOperations api={apiFor(load)} />);
  fireEvent.click(await screen.findByRole('button',{name:'查看资料 <script>paper.pdf'}));
  fireEvent.click(screen.getByRole('button',{name:'刷新知识库'}));
  await screen.findByText('没有符合筛选条件的资料。');
  expect(screen.queryByRole('link',{name:'打开原始 PDF'})).toBeNull();
});
