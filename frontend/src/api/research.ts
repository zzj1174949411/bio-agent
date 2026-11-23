export type ResearchKind = "edger" | "limma-voom" | "batch" | "pathway" | "scrna"
  | "spatial" | "proteomics" | "genome" | "paper";
export type ResearchStatus = "AWAITING_APPROVAL" | "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "INTERRUPTED" | "CANCELLED";
type ResearchValue = string | number | boolean | null;
export type ResearchPlan = { kind: ResearchKind } & Record<string, ResearchValue>;
export type ResearchSource = {
  source_id: string;
  accession: string;
  catalog_url: string;
  download_url: string;
  processing: string;
  download_sha256: string;
};
export type PublicSearch = {
  items: Array<{
    source_id: string;
    accession: string;
    provider: string;
    title: string;
    url: string;
    files: string;
    preparation: string;
    importable: boolean;
  }>;
  unavailable: string[];
};
export type PaperCatalog = {
  items: Array<{
    id: string;
    doi: string;
    version: string;
    citation: string;
    article: string;
    pdf: string;
    accession: string;
    preparation: string;
    sources: Array<{ id: string; title: string; url: string }>;
    targets: Array<{
      id: string;
      label: string;
      page: number;
      method: string;
      comparison: string;
      reference: string;
    }>;
  }>;
};
export type ResearchRun = {
  id: string;
  digest: string;
  created_at: string;
  status: ResearchStatus;
  plan: ResearchPlan;
  source?: ResearchSource | null;
  chat_binding?: { turn_id: string; user_message_id: string; goal: string;
    rationale: string; environment: Record<string, string>; files: Record<string, [string, string]> } | null;
  input_hashes: Record<string, string>;
  summary: Record<string, ResearchValue | object> | null;
  error: string | null;
  artifacts: Array<{ name: string; sha256: string; size: number }>;
};
