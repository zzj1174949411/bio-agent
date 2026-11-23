import { render,screen } from '@testing-library/react';
import { expect,test,vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { KnowledgePortal } from './KnowledgePortal';
vi.mock('../../features/knowledge/KnowledgeManager',()=>({KnowledgeManager:()=> <h1>知识库管理</h1>}));
test('knowledge has its own page and return links without project initialization',async()=>{
  const bootstrap=vi.fn().mockResolvedValue(undefined),projects=vi.fn();
  const empty = vi.fn().mockResolvedValue({items: []});
  render(<KnowledgePortal api={{bootstrap,projects, knowledgeBases: empty, assessmentModels: empty,
    assessmentDatasets: empty, assessments: empty, assessmentExampleUrl: () => '/template'} as unknown as ApiClient}/>);
  expect((await screen.findByRole('link',{name:'返回管理中台'})).getAttribute('href')).toBe('/control-center/');
  expect(screen.getByRole('link',{name:'进入 Agent'}).getAttribute('href')).toBe('/agent/');
  expect(await screen.findByRole('button',{name:'管理知识库'})).toBeTruthy();
  expect(projects).not.toHaveBeenCalled();
});
test('offers the new import and assessment workspace', async () => {
  const empty = vi.fn().mockResolvedValue({items: []});
  render(<KnowledgePortal api={{bootstrap: async () => {}, knowledgeBases: empty,
    assessmentDatasets: empty, assessmentModels: empty, assessments: empty,
    assessmentExampleUrl: () => '/template'} as unknown as ApiClient}/>);
  expect(await screen.findByRole('heading', {name: '导入并评测'})).toBeVisible();
});
