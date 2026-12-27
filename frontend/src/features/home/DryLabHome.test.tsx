import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DryLabHome } from './DryLabHome';

describe('DryLabHome', () => {
  it('renders 4-category templates, filters tools by entity and query, and launches prompts', () => {
    const onLaunchPrompt = vi.fn();
    render(
      <DryLabHome
        mcpCount={1}
        skillCount={2}
        onLaunchPrompt={onLaunchPrompt}
        onOpenSettings={vi.fn()}
      />,
    );

    expect(screen.getByText(/今天想推进哪项科研假设/)).toBeInTheDocument();
    expect(screen.getByText('私有文献证据问答')).toBeInTheDocument();
    expect(screen.getByText('ABL1 药物重定位闭环')).toBeInTheDocument();

    // Filter by AIDD entity
    fireEvent.click(screen.getByRole('button', { name: /小分子 AIDD/ }));
    expect(screen.getByText('AIDD 候选库 QC / AD / ADMET 审计')).toBeInTheDocument();
    expect(screen.queryByText('Bulk RNA-seq 差异与通路富集')).not.toBeInTheDocument();

    // Search within catalog
    fireEvent.click(screen.getByRole('button', { name: /全部/ }));
    fireEvent.change(screen.getByPlaceholderText(/搜索干实验工具/), {
      target: { value: 'MM-GBSA' },
    });
    expect(screen.getByText('MD 稳定性与 MM-GBSA 物理审计')).toBeInTheDocument();
    expect(screen.queryByText('单细胞 Seurat 聚类与自动注释')).not.toBeInTheDocument();

    // Clicking "填入对话" invokes onLaunchPrompt with the tool prompt
    fireEvent.click(screen.getByRole('button', { name: '填入对话' }));
    expect(onLaunchPrompt).toHaveBeenCalledTimes(1);
    expect(onLaunchPrompt.mock.calls[0][0]).toContain('aidd_audit_md_mmpbsa');
  });
});
