import { render,screen } from '@testing-library/react';
import { expect,test,vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { KnowledgePortal } from './KnowledgePortal';
vi.mock('../../features/knowledge/KnowledgeManager',()=>({KnowledgeManager:()=> <h1>知识库管理</h1>}));
test('knowledge has its own page and return links without project initialization',async()=>{
  const bootstrap=vi.fn().mockResolvedValue(undefined),projects=vi.fn();
  render(<KnowledgePortal api={{bootstrap,projects} as unknown as ApiClient}/>);
  expect((await screen.findByRole('link',{name:'返回管理中台'})).getAttribute('href')).toBe('/control-center/');
  expect(screen.getByRole('link',{name:'进入 Agent'}).getAttribute('href')).toBe('/agent/');
  expect(await screen.findByRole('heading',{name:'知识库管理'})).toBeTruthy();
  expect(projects).not.toHaveBeenCalled();
});
