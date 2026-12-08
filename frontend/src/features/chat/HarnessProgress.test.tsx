import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { HarnessProgress } from './HarnessProgress';

describe('HarnessProgress', () => {
  it('keeps the operation trace collapsed until the user opens it', () => {
    const { container } = render(<HarnessProgress turnId="t" events={[
      { seq: 1, kind: 'harness.step.completed', payload: { turn_id: 't', step_id: 's' } },
      { seq: 2, kind: 'harness.tool.completed', payload: { turn_id: 't', step_id: 's', call_id: 'c', tool: 'geo_import', status: 'SUCCEEDED', reasoning_content: 'PRIVATE_REASONING' } },
    ]} />);
    const toggle = screen.getByText('运行轨迹', { selector: 'summary' });
    const trace = toggle.closest('details');
    expect(trace).not.toHaveAttribute('open');
    expect(screen.getByText(/geo_import/)).not.toBeVisible();
    expect(screen.queryByText('PRIVATE_REASONING')).not.toBeInTheDocument();
    expect(container).not.toHaveTextContent('候选已保存');
    fireEvent.click(toggle);
    expect(trace).toHaveAttribute('open');
    expect(screen.getByText(/geo_import/)).toBeVisible();
  });
  it('replays by step identity and renders only safe progress fields', () => {
    const events = [
      { seq: 1, kind: 'harness.tool.started', payload: { turn_id: 't', step_id: 's', call_id: 'c', tool: 'read_context_record', content: 'SECRET' } },
      { seq: 2, kind: 'harness.tool.completed', payload: { turn_id: 't', step_id: 's', call_id: 'c', tool: 'read_context_record', status: 'SUCCEEDED' } },
      { seq: 3, kind: 'harness.review.completed', payload: { turn_id: 't', step_id: 's', status: 'checked_facts', checked_facts: 2, unverified_interpretation: true } },
    ];
    render(<HarnessProgress events={[...events, events[0]]} turnId="t" />);
    expect(screen.getAllByText(/read_context_record/)).toHaveLength(1);
    expect(screen.getByText(/已核对 2 项事实/)).toBeInTheDocument();
    expect(screen.getByText(/解释未验证/)).toBeInTheDocument();
    expect(screen.queryByText('SECRET')).not.toBeInTheDocument();
  });
  it('does not move progress into another turn', () => {
    const { container } = render(<HarnessProgress events={[{ seq: 1, kind: 'harness.step.started', payload: { turn_id: 'old', step_id: 's' } }]} turnId="new" />);
    expect(container).toBeEmptyDOMElement();
  });
});

it('distinguishes an initial rejected candidate from a successful repaired final', () => {
  render(<HarnessProgress turnId="t" events={[
    {seq: 1, kind: 'harness.review.completed', payload: {turn_id: 't', step_id: 'original', phase: 'initial', status: 'rejected', checked_facts: 1}},
    {seq: 2, kind: 'harness.step.completed', payload: {turn_id: 't', step_id: 'repair'}},
    {seq: 3, kind: 'harness.review.completed', payload: {turn_id: 't', step_id: 'repair', phase: 'final', status: 'checked_facts', checked_facts: 1}},
  ]} />);
  expect(screen.queryByText(/显示权威摘要/)).not.toBeInTheDocument();
  expect(screen.queryByText(/等待审查/)).not.toBeInTheDocument();
  expect(screen.getByText(/初审发现待修订项/)).toBeInTheDocument();
  expect(screen.getByText(/已核对 1 项事实/)).toBeInTheDocument();
});

it('shows a rejected final after evidence drift', () => {
  render(<HarnessProgress turnId="t" events={[
    {seq: 1, kind: 'harness.review.completed', payload: {turn_id: 't', step_id: 's', phase: 'initial', status: 'checked_facts', checked_facts: 1}},
    {seq: 2, kind: 'harness.review.completed', payload: {turn_id: 't', step_id: 's', phase: 'final', status: 'rejected', checked_facts: 0}},
  ]} />);
  expect(screen.getByText(/显示权威摘要与未解决项/)).toBeInTheDocument();
  expect(screen.queryByText(/已核对 1 项事实/)).not.toBeInTheDocument();
});
