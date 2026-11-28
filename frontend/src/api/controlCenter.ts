export type TaskStatus = 'PREPARING' | 'WAITING' | 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED' | 'UNKNOWN';
export type SourceId = 'bioagent' | 'rag' | 'research' | 'workflow';
export const sourceNames: Record<SourceId, string> = {
  bioagent: 'Bio-Agent 分析', rag: 'RAG 文献处理',
  research: 'Bio-Agent 分析流程', workflow: 'Bio-Agent 多步骤工作流',
};
export interface ProgressStep {
  id: string; title: string;
  state: 'PENDING' | 'STARTING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | 'INTERRUPTED' | 'NEEDS_REVIEW';
  started_at: string | null; finished_at: string | null;
}
export interface TaskProgress {
  steps: ProgressStep[]; updated_at: string; completed_steps: number; total_steps: number;
}
export interface ControlTask {
  id: string; source_id: SourceId; native_id: string; kind: 'analysis' | 'document' | 'research' | 'workflow';
  raw_status: string; status: TaskStatus; stage: string; updated_at: string | null; started_at: string | null;
  qc_status: 'PASS' | 'WARN' | 'FAIL' | null;
  evidence_status: 'VERIFIED' | 'INDEX_ONLY' | 'INVALID' | 'SOURCE_RECORD';
  title?: string | null; project_id?: string | null; conversation_id?: string | null;
  project_title?: string | null; conversation_title?: string | null;
  progress?: TaskProgress | null; artifact_count?: number | null;
}
export function agentConversationHref(
  agentBase: string,
  task: Pick<ControlTask, 'project_id' | 'conversation_id'>,
): string | null {
  if (!task.conversation_id) return null;
  const params = new URLSearchParams();
  if (task.project_id) params.set('project', task.project_id);
  params.set('chat', task.conversation_id);
  return `${agentBase}${agentBase.includes('?') ? '&' : '?'}${params.toString()}`;
}
export function taskStage(task: ControlTask): string {
  return task.progress?.steps.find(step => ['STARTING', 'RUNNING', 'FAILED', 'INTERRUPTED', 'NEEDS_REVIEW'].includes(step.state))?.title ?? task.stage;
}
export interface ControlSource {
  id: SourceId; label: string; availability: 'AVAILABLE' | 'DEGRADED' | 'UNAVAILABLE';
  observed_at: string; truncated: boolean; issue_count: number; error_code: string | null;
}
export interface ControlSnapshot {
  observed_at: string; sources: ControlSource[]; tasks: ControlTask[]; counts: Record<TaskStatus, number>;
}
