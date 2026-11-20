export type ResearchKind = "edger" | "limma-voom" | "batch" | "pathway" | "scrna";
export type ResearchStatus = "AWAITING_APPROVAL" | "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "INTERRUPTED";
type ResearchValue = string | number | boolean | null;
export type ResearchRun = {
  id: string;
  digest: string;
  created_at: string;
  status: ResearchStatus;
  plan: { kind: ResearchKind } & Record<string, ResearchValue>;
  input_hashes: Record<string, string>;
  summary: Record<string, ResearchValue | object> | null;
  error: string | null;
  artifacts: Array<{ name: string; sha256: string; size: number }>;
};
