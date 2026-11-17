import { fireEvent,render,screen,waitFor } from '@testing-library/react';
import { expect,test,vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { Dashboard } from './Dashboard';
const tasks={observed_at:'2026-11-12T00:00:00Z',sources:[],tasks:[],counts:{RUNNING:0,WAITING:0,FAILED:0,UNKNOWN:0}};
const knowledge={observed_at:'2026-11-12T00:00:00Z',bases:[{id:'one',name:'Papers',total:12,status_counts:{READY:8,PARSED:4}}],bases_truncated:false,scope_total:12,status_counts:{READY:8,PARSED:4},items:[],filtered_total:12,offset:0,limit:5};
test('independent wall exposes both portals and only reads monitoring APIs',async()=>{
  const bootstrap=vi.fn(),projects=vi.fn();
  const api={controlSnapshot:vi.fn().mockResolvedValue(tasks),controlKnowledge:vi.fn().mockResolvedValue(knowledge),bootstrap,projects} as unknown as ApiClient;
  render(<Dashboard api={api}/>);
  expect((await screen.findByRole('link',{name:'进入 Bio-Agent'})).getAttribute('href')).toBe('/agent/');
  expect(screen.getByRole('link',{name:'进入知识库'}).getAttribute('href')).toBe('/knowledge/');
  await waitFor(()=>expect(screen.getByTestId('document-total').textContent).toBe('12'));
  expect(bootstrap).not.toHaveBeenCalled();expect(projects).not.toHaveBeenCalled();
  expect(document.querySelector('.sidebar')).toBeNull();
  expect(screen.queryByText('后续接入')).toBeNull();
});
test('unavailable data is unknown while another source remains visible',async()=>{
  const api={controlSnapshot:vi.fn().mockRejectedValue(new Error('private-key')),controlKnowledge:vi.fn().mockResolvedValue(knowledge)} as unknown as ApiClient;
  render(<Dashboard api={api}/>);
  await screen.findByText('任务数据暂不可用');
  expect(screen.getByTestId('analysis-running').textContent).toBe('—');
  expect(screen.getByTestId('document-total').textContent).toBe('12');
  expect(screen.queryByText('private-key')).toBeNull();
});
test('opens monitoring details inside the independent console',async()=>{
  const api={controlSnapshot:vi.fn().mockResolvedValue(tasks),controlKnowledge:vi.fn().mockResolvedValue(knowledge)} as unknown as ApiClient;
  render(<Dashboard api={api}/>);
  fireEvent.click(screen.getByRole('tab',{name:'知识运营'}));
  expect(await screen.findByRole('heading',{name:'知识库运营'})).toBeTruthy();
  expect(await screen.findByLabelText('资料概况')).toBeTruthy();
});
