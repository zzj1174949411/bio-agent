import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ApiClient } from '../api/client';
import type { StepArtifactGroup } from '../api/stepArtifacts';
import { StepArtifactDrawer } from './StepArtifactDrawer';

const SAMPLE_STEPS: StepArtifactGroup[] = [
  {
    step_index: 1,
    source_kind: 'aidd',
    run_id: 'run-aidd-1111',
    title: 'ABL1 激酶候选库示例审计',
    status: 'COMPLETED',
    created_at: '2026-12-27T08:00:00Z',
    artifacts: [
      {
        name: 'aidd_audit_results.csv',
        label: '分子筛选结果表 (2D)',
        sha256: 'abc1234567890def',
        download_url: '/api/v1/control-center/aidd/runs/run-aidd-1111/artifacts/aidd_audit_results.csv',
        preview_kind: 'aidd_molecules_2d',
      },
      {
        name: 'manifest.json',
        label: 'SHA-256 溯源清单',
        sha256: 'fff9998887776665',
        download_url: '/api/v1/control-center/aidd/runs/run-aidd-1111/artifacts/manifest.json',
        preview_kind: 'json',
      },
    ],
  },
];

function makeApi(): ApiClient {
  return {
    readArtifact: vi.fn().mockResolvedValue({
      blob: new Blob(['molecule_id,smiles,decision\nABL1_IMATINIB_ET,Cc1ccc(C)cc1,RECOMMEND\n'], {
        type: 'text/csv',
      }),
      type: 'text/csv',
    }),
    aiddDepictUrl: vi.fn((smi: string) => `/api/v1/control-center/aidd/depict?smiles=${encodeURIComponent(smi)}`),
  } as unknown as ApiClient;
}

describe('StepArtifactDrawer', () => {
  it('renders step-grouped artifacts, download links, and sends selected files to Agent for audit', async () => {
    const api = makeApi();
    const onSelectForAudit = vi.fn();

    render(
      <StepArtifactDrawer
        api={api}
        steps={SAMPLE_STEPS}
        selectedRefs={[]}
        onToggleSelect={vi.fn()}
        onAskAgentAudit={onSelectForAudit}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText(/Step 1/)).toBeInTheDocument();
    expect(screen.getByText('aidd_audit_results.csv')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /下载 aidd_audit_results\.csv/ })).toHaveAttribute(
      'href',
      '/api/v1/control-center/aidd/runs/run-aidd-1111/artifacts/aidd_audit_results.csv',
    );

    // Click to preview the AIDD 2D molecule table
    fireEvent.click(screen.getByRole('button', { name: /预览 aidd_audit_results\.csv/ }));
    await waitFor(() => {
      expect(screen.getAllByText('ABL1_IMATINIB_ET').length).toBeGreaterThan(0);
    });
    expect(screen.getByAltText(/ABL1_IMATINIB_ET 2D/)).toBeInTheDocument();

    // Direct 1-click "交给 Agent 审计" button on the artifact
    fireEvent.click(screen.getByRole('button', { name: /交给 Agent 审计 aidd_audit_results\.csv/ }));
    expect(onSelectForAudit).toHaveBeenCalledTimes(1);
    expect(onSelectForAudit).toHaveBeenCalledWith([
      expect.objectContaining({
        source_kind: 'aidd',
        run_id: 'run-aidd-1111',
        filename: 'aidd_audit_results.csv',
      }),
    ]);
  });
});
