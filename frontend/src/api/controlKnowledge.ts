export type DocumentStatus = 'QUEUED' | 'PARSING' | 'PARSED' | 'INDEXING' | 'READY' | 'FAILED' | 'CANCELLED' | 'UNKNOWN';
export interface LibrarySummary { id:string; name:string; total:number; status_counts:Record<DocumentStatus,number> }
export interface OperationDocument {
  id:string; base_id:string; filename:string; source_sha256:string; created_at:string;
  status:DocumentStatus; current_revision:string; published_revision:string|null; parser_version:string|null;
  parse_job_id:string|null; parse_status:DocumentStatus|null; parse_stage:string|null; parse_error:string|null;
  index_revision:string|null; index_model:string|null; index_dimension:number|null; index_record_matches:boolean;
  index_job:{id:string;status:string;error_code:string|null;model_identity:string;updated_at:string}|null;
  issues:string[];
}
export interface KnowledgeSnapshot {
  observed_at:string; bases:LibrarySummary[]; bases_truncated:boolean; scope_total:number;
  status_counts:Record<DocumentStatus,number>; filtered_total:number; items:OperationDocument[];
  limit:number; offset:number;
}
