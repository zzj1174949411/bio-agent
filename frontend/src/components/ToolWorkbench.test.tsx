import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ToolWorkbench } from './ToolWorkbench';

describe('ToolWorkbench', () => {
  it('supports Input/Advanced tabs, About provenance drawer, multi-tab outputs, and Ask Agent handoff', () => {
    const onRun = vi.fn();
    const onTryExample = vi.fn();
    const onAskAgent = vi.fn();

    render(
      <ToolWorkbench
        title="AIDD 模型划分评测"
        overline="LAYER 1 · MODEL BENCHMARK"
        subtitle="确定性评估 Random / Scaffold / Source OOF 指标与偏差归因。"
        aboutContent={<p>证据边界：示例为已核实 13 折汇总指标。</p>}
        inputPane={<div>基础输入区</div>}
        advancedPane={<div>高级阈值参数区</div>}
        hasResult={true}
        busy={false}
        onRun={onRun}
        onTryExample={onTryExample}
        onAskAgent={onAskAgent}
        outputTabs={[
          { id: 'analysis', label: 'Analysis 图表', content: <div>图表视图</div> },
          { id: 'data', label: 'Data 数据', content: <div>数据表视图</div> },
          { id: 'files', label: 'Files 产物', content: <div>产物下载视图</div> },
        ]}
      />,
    );

    // Input vs Advanced toggle
    expect(screen.getByText('基础输入区')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Advanced' }));
    expect(screen.getByText('高级阈值参数区')).toBeInTheDocument();

    // About provenance drawer toggle
    fireEvent.click(screen.getByRole('button', { name: '关于与证据边界' }));
    expect(screen.getByText(/已核实 13 折汇总指标/)).toBeInTheDocument();

    // Multi-tab outputs
    expect(screen.getByText('图表视图')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Files 产物' }));
    expect(screen.getByText('产物下载视图')).toBeInTheDocument();

    // Actions
    fireEvent.click(screen.getByRole('button', { name: '带着当前结果问智能体' }));
    expect(onAskAgent).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: '免费试用示例' }));
    expect(onTryExample).toHaveBeenCalledTimes(1);
  });
});
