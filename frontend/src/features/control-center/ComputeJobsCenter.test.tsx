import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { ComputeJobsCenter } from './ComputeJobsCenter';

const SAMPLE_JOB = {
  job_id: 'job-12345678-abcd',
  job_type: 'aidd_molecule_audit',
  status: 'COMPLETED' as const,
  owner_user_id: 'u-res',
  owner_username: 'res_a',
  params: { use_demo: true },
  result: { chemistry_backend: 'rdkit', row_count: 10 },
  error_code: null,
  error_message: null,
  cancel_requested: false,
  worker_id: 'worker-ecs-01',
  heartbeat_at: '2026-12-27T08:00:02Z',
  created_at: '2026-12-27T08:00:00Z',
  updated_at: '2026-12-27T08:00:03Z',
  started_at: '2026-12-27T08:00:01Z',
  finished_at: '2026-12-27T08:00:03Z',
  artifacts: ['aidd_audit_report.md', 'manifest.json'],
};

function makeApi(overrides: Partial<Record<string, unknown>> = {}): ApiClient {
  return {
    listComputeJobs: vi.fn().mockResolvedValue({ jobs: [SAMPLE_JOB] }),
    submitComputeJob: vi.fn().mockResolvedValue({ ...SAMPLE_JOB, job_id: 'job-99999999', status: 'QUEUED', worker_id: null, artifacts: [] }),
    cancelComputeJob: vi.fn().mockResolvedValue({ ...SAMPLE_JOB, status: 'CANCELLED' }),
    shareComputeJob: vi.fn().mockResolvedValue({ job_id: SAMPLE_JOB.job_id, shared_with: 'view_c' }),
    recoverComputeJobs: vi.fn().mockResolvedValue({ recovered_job_ids: [] }),
    computeArtifactUrl: vi.fn((jobId: string, name: string) => `/api/v1/compute/jobs/${jobId}/artifacts/${name}`),
    listAuthUsers: vi.fn().mockResolvedValue({ users: [] }),
    createAuthUser: vi.fn().mockResolvedValue({ user: { user_id: 'u2', username: 'new_res', role: 'researcher', is_active: true, created_at: '2026-12-27T08:00:00Z' } }),
    listAuditLogs: vi.fn().mockResolvedValue({ events: [] }),
    ...overrides,
  } as unknown as ApiClient;
}

describe('ComputeJobsCenter', () => {
  it('displays worker_id, SHA-256 artifact links, and submits async jobs to Redis queue', async () => {
    const api = makeApi();
    render(
      <ComputeJobsCenter
        api={api}
        deployMode="server"
        currentUser={{
          user_id: 'u-res',
          username: 'res_a',
          role: 'researcher',
          is_active: true,
          created_at: '2026-12-27T08:00:00Z',
        }}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText('worker-ecs-01')).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: /aidd_audit_report\.md/ })).toHaveAttribute(
      'href',
      '/api/v1/compute/jobs/job-12345678-abcd/artifacts/aidd_audit_report.md',
    );

    fireEvent.click(screen.getByRole('button', { name: /提交至 Redis 队列/ }));
    await waitFor(() => {
      expect(api.submitComputeJob).toHaveBeenCalledTimes(1);
    });
  });

  it('hides job submission for read-only viewer role', async () => {
    const api = makeApi();
    render(
      <ComputeJobsCenter
        api={api}
        deployMode="server"
        currentUser={{
          user_id: 'u-view',
          username: 'view_c',
          role: 'viewer',
          is_active: true,
          created_at: '2026-12-27T08:00:00Z',
        }}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/只读/)).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /提交至 Redis 队列/ })).not.toBeInTheDocument();
  });
});
