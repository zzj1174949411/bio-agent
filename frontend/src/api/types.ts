export type Project = { id: string; title: string; archived: boolean; deleted?: boolean };
export type ModelDiagnostic = { stage: "preparing" | "chat" | "retrieving" | "generating" | "validating" | "probe"; exception_category: "timeout" | "connection" | "http" | "validation" | "protocol" | "internal"; http_status: number | null; request_id: string | null };
export type Conversation = Project & { agent_instructions?: string; instructions_revision?: number; selected_evidence_bundle_ids?: string[]; project_id: string; selected_profile_id: string | null; geo_source_id?: string | null; geo_search_id?: string | null; selected_knowledge_base_ids?: string[]; knowledge_mode?: "rag" | "hybrid" };
export type Message = { id: string; role: "user" | "assistant"; content: string; partial: boolean; dataset_ids: string[]; turn_id?: string; knowledge_ask_id?: string | null };
export type TurnRouting = {
  route: "llm" | "rag" | "chat_memory" | "controlled" | "rag_then_workflow" | "clarify" |
    "legacy_actions" | "geo_selection" | "resume" | "not_dispatched" | null;
  source: "jev" | "legacy" | "deterministic";
  reason_code: string;
  workflow_status?: "pending_evidence" | "pending_plan" | "awaiting_approval" | "blocked" | "cancelled" | null;
};
export type Turn = { id: string; status: string; run_id: string | null; updated_at?: string; error_code?: string | null; diagnostic?: ModelDiagnostic | null; input_revision: number; pending_input: { request_id: string; revision: number; question: string } | null; pending_tool_call?: Record<string, unknown> | null; routing?: TurnRouting | null; harness_version?: "legacy" | "v2"; resumable?: boolean; recovery_revision?: number };
export type ModelProfile = { connection_id?: string | null; connection_label?: string; catalog_metadata?: Record<string,unknown>; id: string; label: string; provider: string; model: string; base_url: string; credential_configured: boolean; credential_error?: string; read_only?: boolean; revision?: number; structured_method?: string; thinking?: string };
export type DatasetOption = { id: string; label: string };
export type ProfileOption = { id: string; label: string; model?: string; connection_label?: string };
export type RunSummary = { status: string; qc_status?: string | null; qcStatus?: string | null; report_url?: string | null; reportUrl?: string | null; plots?: Array<{ name: string; url: string }>; artifacts?: Artifact[] };
export type ResearchWorkflow = {
  id: string; conversation_id: string; title: string;
  revision: number; state_version: number; status: string; cancel_requested: boolean;
  plan: { sha256: string; steps: {
    tool_id: string; tool_version: string | null;
    step: {
      id: string; title: string; depends_on: string[]; tool: { method_evidence: string[] };
      input: { kind: string; dataset_id?: string };
      comparison: { numerator: string; denominator: string; factor: string };
      options: { alpha: number; lfc_shrink: boolean };
      outputs: { id: string; name: string; kind: string }[];
    };
  }[] };
  steps: {
    step_id: string; state: string; error_code: string | null; qc_status?: string | null;
    artifacts: { output_id: string; run_id: string; artifact_id: string; sha256: string }[];
  }[];
};
export type Artifact = { artifact_id?: string; name: string; url: string; sha256?: string; media_type?: string };
export type GeoDataKind = "RAW_COUNTS" | "NORMALIZED" | "UNKNOWN" | "UNSUPPORTED";
export type GeoCandidate = { id: string; source_id?: string; accession?: string; file_name: string; size_bytes: number | null; data_kind: GeoDataKind; evidence: string[]; compression?: "NONE" | "GZIP" };
export type GeoField = { name: string; value: string; origin?: string };
export type GeoSample = { accession: string; title?: string | null; organism?: string | null; platform?: string | null; characteristics?: GeoField[] };
export type GeoSource = { id: string; accession: string; title?: string | null; organisms?: string[]; platforms?: string[]; samples: GeoSample[]; candidates: GeoCandidate[]; warnings?: string[] };
export type GeoSourceState = { id: string; accession: string; status: string; revision: number; source: GeoSource | null; error_code?: string | null };
export type GeoMappingPreview = { feature_columns: string[]; sample_columns: string[]; suggested_sample_map: Record<string, string>; raw_sha256?: string; headers?: string[]; unmapped_source_samples?: string[] };
export type GeoImportState = { id: string; source_id: string; candidate_id: string; revision: number; status: string; dataset_id?: string | null; error_code?: string | null; preview: GeoMappingPreview | null; raw_sha256: string | null; bytes_downloaded?: number; saved_path?: string | null; export_error_code?: string | null; user_message_id?: string | null; inspection?: { summary: string; headers?: string[]; prefix_only?: boolean; recommendations?: string[] }; };
export type DatasetSearchQuery = { text: string; provider: "geo"; organism: string | null; tissue: string | null; technology: string | null; page_token: string | null; page_size: number };
export type DatasetSearchHit = { provider: "geo"; source_id: string; title: string; summary: string | null; organisms: string[]; platforms: string[]; sample_count: number | null; published_at: string | null; source_uri: string; evidence: { provider: "geo"; source_id: string; source_uri: string; retrieved_at: string; content_sha256: string }; analysis_readiness: "NEEDS_INSPECTION" | "UNSUPPORTED" | "UNKNOWN" };
export type GeoSearchState = { id: string; status: string; revision: number; query_hash: string; query: DatasetSearchQuery; items: DatasetSearchHit[]; result_count: number; total: number; next_page_token: string | null; source_id: string | null; error_code: string | null };
export type GeoSearchRequest = Pick<DatasetSearchQuery, "text" | "provider" | "organism" | "tissue" | "technology" | "page_size">;
export type GeoSelection = { source_id: string; candidate_id: string; raw_sha256: string; feature_column: string; sample_columns: string[]; sample_map: Record<string, string>; groups: Record<string, string>; group_factor: string; numerator: string; denominator: string; revision: number; confirmed_raw_type?: "RAW_COUNTS"; excluded_samples?: string[]; evidence: string[] };
export type SkillRecord = { id: string; name: string; description: string; root_id: string; relative_path: string; sha256: string; enabled: boolean; requested_tools?: string[] | null };
export type SkillReference = { relative_path: string; content: string; sha256: string };
export type SkillSnapshot = { skill_id: string; name: string; description: string; content: string; sha256: string; references: SkillReference[] };
export type SkillDetail = { record: SkillRecord; snapshot?: SkillSnapshot };
export type SkillScanError = { relative_path: string; code: string };
export type McpStdio = { executable: string; argv: string[]; cwd: string; env_refs: Record<string, string> };
export type McpHttp = { endpoint: string; header_refs: Record<string, string> };
export type McpServer = { id: string; label: string; transport: "stdio" | "http"; enabled: boolean; revision: number; stdio?: McpStdio | null; http?: McpHttp | null; protocol_version?: string | null };
export type ToolPolicy = "DENY" | "CONFIRM" | "ALLOW_READ";
export type ToolDescriptor = { qualified_name: string; server_id: string; tool_name: string; description: string; input_schema: Record<string, unknown>; output_schema?: Record<string, unknown> | null; schema_hash: string; policy: ToolPolicy; connection_revision: number; capability_revision: string };
export type ToolApprovalRequest = { id: string; callId?: string; tool: string; target: string; arguments: Record<string, unknown>; capabilityRevision: string; argumentsHash: string; expiresAt: string; currentCapabilityRevision?: string; result?: unknown; errorCode?: string | null };
export type ContextUsage = {
  profile_id: string; profile_revision: number; model: string; provider: string; phase: string;
  estimated: boolean; estimation_method: string; estimated_input_tokens: number;
  breakdown: Record<string, number>; context_window: number | null; capacity_source: string;
  capacity_checked_at?: string | null; capacity_reference?: string | null;
  app_input_budget: number; effective_input_budget: number; output_reserve: number;
  safety_headroom: number; ratio: number | null; compression_threshold: number | null;
  compression_enabled: boolean; threshold_reached: boolean; over_budget: boolean;
  request_hash: string; message_count: number; summary_revision: number | null;
  compaction_status?: string; compaction_error?: string;
  before_tokens?: number; after_tokens?: number;
};
