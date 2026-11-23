import type { EvidenceRef } from './knowledge';

export type AssessmentMode = 'import' | 'ingest' | 'indexed';
export type ReferenceDataset = { id: string; name: string; version: number; digest: string; questions: number };
export type AssessmentModel = { id: string; label: string; model: string; supported: boolean; reason?: string };
export type AssessmentSummary = {
  id: string; status: string; error_code: string | null; created_at: string; base_name?: string;
  options: { mode: AssessmentMode; base_id: string };
};
type Grade = 'correct' | 'partial' | 'incorrect' | null;
export type AssessmentPhase = {
  status: string;
  usage?: { input_tokens: number; output_tokens: number; total_tokens: number } | null;
  answer?: string;
  citations?: EvidenceRef[];
  judgment?: {
    correctness: Grade; faithfulness: Grade; covered_claims: number[] | null; supported_citations: string[] | null;
    unsupported_claims: string[] | null; numbers_and_units: Grade; abstention: Grade; reason: string;
  };
};
export type AssessmentQuestion = {
  reference: {
    id: string; question: string; reference_answer: string | null; reference_claims: string[];
    answerable: boolean | null;
  };
  status: string; error_code?: string;
  anchor_status?: string; anchors?: { document_id: string; page: number; quote: string | null }[];
  metrics?: [number, number] | null;
  ranked?: EvidenceRef[];
  context_refs?: EvidenceRef[];
  context?: { evidence: { chunk_id: string; text: string; context: string }[] };
  phases: { generate?: AssessmentPhase; judge?: AssessmentPhase };
};
export type AssessmentRun = AssessmentSummary & {
  updated_at: string;
  stages: Record<string, string>;
  submitted: number;
  dataset: ReferenceDataset | null;
  documents: Record<string, {
    filename: string; status: string; error_code?: string; parse_seconds?: number;
    index_seconds?: number; index_reused?: boolean; stage?: string; progress?: number; reused: boolean;
    chunking_seconds?: number | null; vector_index_seconds?: number | null;
    index_revision?: string;
  }>;
  sources: Record<string, {
    page_count: number; chunks: number; parser_version: string; chunking_algorithm: string;
  }> | null;
  questions: Record<string, AssessmentQuestion>;
  reserved: { calls: number; input_bytes: number; output_tokens: number };
  models?: Record<string, { snapshot: { model: string; revision: number }; connection_revision: number | null }>;
};
export const assessmentActive = new Set(['QUEUED', 'PARSING', 'INDEXING', 'EVALUATING']);
export const assessmentStatus: Record<string, string> = {
  QUEUED: '排队', PARSING: '解析', PARSED: '已解析', INDEXING: '分块与索引', EVALUATING: '评测',
  COMPLETED: '完成', FAILED: '失败', CANCELLED: '已取消', INTERRUPTED: '已中断，可继续',
  READY: '可检索', CUSTOM: '部分结果', NOT_RUN: '未运行', RUNNING: '进行中',
  RETRIEVAL_FAILED: '检索失败', RESERVED: '已预留调用', BUDGET_EXHAUSTED: '预算已用尽',
  NO_EVIDENCE: '没有可用证据', MODEL_NOT_SELECTED: '未选择模型', INPUT_LIMIT: '模型输入超过上限',
  CONTEXT_LIMIT: '片段超过上下文上限', INTERRUPTED_UNKNOWN: '中断，调用结果未知',
  JUDGMENT_INVALID: '评审格式或引用校验失败', NO_ANNOTATION: '无参考证据标注',
  QUOTE_AMBIGUOUS: '原文摘录定位有歧义', QUOTE_NOT_FOUND: '未找到原文摘录',
  SOURCE_NOT_SELECTED: '参考文献不在本场', PAGE_NOT_INDEXED: '参考页缺少已验证片段',
};
export const assessmentLabel = (value: string) => assessmentStatus[value] ?? value;
