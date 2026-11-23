import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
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

test('research and workflow tasks keep their source labels and source record evidence', async () => {
  const api = { controlSnapshot: vi.fn().mockResolvedValue({
    ...snapshot,
    sources: [
      { ...snapshot.sources[0], id: 'research', label: 'Bio-Agent 分析流程' },
      { ...snapshot.sources[0], id: 'workflow', label: 'Bio-Agent 多步骤工作流' },
    ],
    tasks: [
      { ...snapshot.tasks[0], id: 'research:paper', native_id: 'paper', source_id: 'research', kind: 'research', evidence_status: 'SOURCE_RECORD' },
      { ...snapshot.tasks[0], id: 'workflow:flow', native_id: 'flow', source_id: 'workflow', kind: 'workflow', evidence_status: 'SOURCE_RECORD' },
    ],
  }) } as unknown as ApiClient;
  render(<ControlCenter api={api} onClose={() => {}} />);
  await screen.findByRole('button', { name: '查看任务 paper' });
  const list = within(screen.getByLabelText('任务列表'));
  expect(list.getByText('Bio-Agent 分析流程')).toBeTruthy();
  expect(list.getByText('Bio-Agent 多步骤工作流')).toBeTruthy();
  expect(list.queryByText('RAG 文献处理')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: '查看任务 paper' }));
  expect(within(screen.getByLabelText('任务详情')).getByText('来源持久化状态记录')).toBeTruthy();
  fireEvent.change(screen.getByLabelText('任务来源'), { target: { value: 'workflow' } });
  expect(screen.queryByRole('button', { name: '查看任务 paper' })).toBeNull();
  expect(screen.getByRole('button', { name: '查看任务 flow' })).toBeTruthy();
});

test('task rows identify the research and show its actual current operation', async () => {
  const current = { ...snapshot.tasks[0], source_id: 'research', title: 'Law v2 论文逐图复现',
    project_title: '论文验证', conversation_title: 'GSE63310',
    progress: { completed_steps: 1, total_steps: 3, updated_at: snapshot.observed_at, steps: [
      { id: 'load', title: '读取原始计数', state: 'COMPLETED', started_at: snapshot.observed_at, finished_at: snapshot.observed_at },
      { id: 'qc', title: '低表达过滤与样本检查', state: 'RUNNING', started_at: snapshot.observed_at, finished_at: null },
      { id: 'fit', title: 'limma-voom 拟合', state: 'PENDING', started_at: null, finished_at: null },
    ] },
  };
  const api = { controlSnapshot: vi.fn().mockResolvedValue({ ...snapshot, tasks: [current] }) } as unknown as ApiClient;
  render(<ControlCenter api={api} onClose={() => {}} />);
  const open = await screen.findByRole('button', { name: '查看任务 Law v2 论文逐图复现' });
  const list = within(screen.getByLabelText('任务列表'));
  expect(list.getByText('论文验证 / GSE63310')).toBeTruthy();
  expect(list.getByText('低表达过滤与样本检查')).toBeTruthy();
  expect(list.getByText('已完成 1 / 3 步')).toBeTruthy();
  fireEvent.click(open);
  const detail = within(screen.getByLabelText('任务详情'));
  expect(detail.getByText('limma-voom 拟合')).toBeTruthy();
  expect(detail.getByText('尚未开始')).toBeTruthy();
  expect(detail.getByText('正在执行')).toBeTruthy();
});
