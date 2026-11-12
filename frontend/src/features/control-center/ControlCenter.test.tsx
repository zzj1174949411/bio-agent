import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ControlCenter } from './ControlCenter';
import type { ApiClient } from '../../api/client';

const snapshot = {
  observed_at: '2026-11-12T08:00:00Z',
  sources: [{ id: 'bioagent', label: 'Bio-Agent 分析', availability: 'AVAILABLE', observed_at: '2026-11-12T08:00:00Z', issue_count: 0, truncated: false, error_code: null }],
  tasks: [{ id: 'bioagent:one', source_id: 'bioagent', native_id: 'one', kind: 'analysis', raw_status: 'RUNNING', status: 'RUNNING', stage: 'RUNNING', updated_at: '2026-11-12T07:00:00Z', started_at: null, qc_status: 'WARN', evidence_status: 'INDEX_ONLY' }],
  counts: { RUNNING: 1, QUEUED: 0, WAITING: 0, FAILED: 0, SUCCEEDED: 0, CANCELLED: 0, PREPARING: 0, UNKNOWN: 0 },
};

test('opens knowledge operations tab', async () => {
  const api = { controlSnapshot: vi.fn().mockResolvedValue(snapshot), controlKnowledge: vi.fn().mockResolvedValue({observed_at:'2026-11-12T00:00:00Z',bases:[],bases_truncated:false,scope_total:0,status_counts:{},filtered_total:0,items:[],limit:25,offset:0}) } as unknown as ApiClient;
  render(<ControlCenter api={api} onClose={() => {}} />);
  fireEvent.click(screen.getByRole('tab',{name:'知识库运营'}));
  expect(await screen.findByRole('heading',{name:'知识库运营'})).toBeTruthy();
});

test('shows source stages, filters and explains monitoring limits', async () => {
  const api = { controlSnapshot: vi.fn().mockResolvedValue(snapshot) } as unknown as ApiClient;
  render(<ControlCenter api={api} onClose={() => {}} />);
  fireEvent.click(await screen.findByRole('button', { name: '查看任务 one' }));
  expect(screen.getByText('WARN')).toBeTruthy();
  expect(screen.getByText(/不证明进程仍存活/)).toBeTruthy();
  expect(screen.queryByRole('progressbar')).toBeNull();
  fireEvent.change(screen.getByLabelText('任务状态'), { target: { value: 'FAILED' } });
  expect(screen.getByText('没有符合筛选条件的任务。')).toBeTruthy();
});

test('refresh failure keeps historical snapshot and disables real-time claims', async () => {
  const load = vi.fn().mockResolvedValueOnce(snapshot).mockRejectedValue(new Error('private-key'));
  render(<ControlCenter api={{ controlSnapshot: load } as unknown as ApiClient} onClose={() => {}} />);
  await screen.findByRole('button', { name: '查看任务 one' });
  await waitFor(() => expect(screen.getByRole('button', { name: '刷新任务' }).hasAttribute('disabled')).toBe(false));
  fireEvent.click(screen.getByRole('button', { name: '刷新任务' }));
  expect(await screen.findByRole('alert')).toHaveProperty('textContent', '连接中断，以下为历史快照。');
  expect(screen.getByRole('button', { name: '查看任务 one' })).toBeTruthy();
  expect(screen.queryByText('private-key')).toBeNull();
});

test('first failure and partial source results are not empty success', async () => {
  const load = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ ...snapshot, sources: [{ ...snapshot.sources[0], availability: 'UNAVAILABLE' }] });
  render(<ControlCenter api={{ controlSnapshot: load } as unknown as ApiClient} onClose={() => {}} />);
  expect(await screen.findByRole('alert')).toHaveProperty('textContent', '无法读取任务，请检查本地后端后重试。');
  fireEvent.click(screen.getByRole('button', { name: '刷新任务' }));
  expect(await screen.findByText(/部分来源不可用/)).toBeTruthy();
});

test('does not overlap refreshes and ignores completion after unmount', async () => {
  let finish!: (value: typeof snapshot) => void;
  const load = vi.fn().mockImplementation(() => new Promise(resolve => { finish = resolve; }));
  const view = render(<ControlCenter api={{ controlSnapshot: load } as unknown as ApiClient} onClose={() => {}} />);
  expect(screen.getByRole('button', { name: '刷新任务' }).hasAttribute('disabled')).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: '刷新任务' }));
  expect(load).toHaveBeenCalledTimes(1);
  view.unmount();
  await act(async () => { finish(snapshot); });
  expect(load).toHaveBeenCalledTimes(1);
});
