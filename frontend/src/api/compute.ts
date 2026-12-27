export type ComputeJobStatus = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export type ComputeJobType =
  | 'aidd_molecule_audit'
  | 'aidd_split_eval'
  | 'aidd_md_audit'
  | 'aidd_pocket_parse';

export interface ComputeJob {
  job_id: string;
  job_type: ComputeJobType | string;
  status: ComputeJobStatus;
  owner_user_id: string;
  owner_username: string;
  params: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error_code: string | null;
  error_message: string | null;
  cancel_requested: boolean;
  worker_id: string | null;
  heartbeat_at: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
  artifacts: string[];
}
