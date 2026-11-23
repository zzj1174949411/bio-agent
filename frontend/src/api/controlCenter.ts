export type TaskStatus = 'PREPARING' | 'WAITING' | 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED' | 'UNKNOWN';
export type SourceId = 'bioagent' | 'rag' | 'research' | 'workflow';
export const sourceNames: Record<SourceId, string> = {
  bioagent: 'Bio-Agent 分析', rag: 'RAG 文献处理',
  research: 'Bio-Agent 分析流程', workflow: 'Bio-Agent 多步骤工作流',
};
export interface ControlTask {
  id: string; source_id: SourceId; native_id: string; kind: 'analysis' | 'document' | 'research' | 'workflow';
  raw_status: string; status: TaskStatus; stage: string; updated_at: string | null; started_at: string | null;
  qc_status: 'PASS' | 'WARN' | 'FAIL' | null;
  evidence_status: 'VERIFIED' | 'INDEX_ONLY' | 'INVALID' | 'SOURCE_RECORD';
}
export interface ControlSource {
  id: SourceId; label: string; availability: 'AVAILABLE' | 'DEGRADED' | 'UNAVAILABLE';
  observed_at: string; truncated: boolean; issue_count: number; error_code: string | null;
}
export interface ControlSnapshot {
  observed_at: string; sources: ControlSource[]; tasks: ControlTask[]; counts: Record<TaskStatus, number>;
}
