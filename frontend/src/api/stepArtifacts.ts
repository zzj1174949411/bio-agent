export type ArtifactPreviewKind =
  | 'aidd_molecules_2d'
  | 'pocket_3d'
  | 'aidd_split_chart'
  | 'aidd_md_chart'
  | 'table'
  | 'image'
  | 'html'
  | 'markdown'
  | 'json'
  | 'file';

export interface StepArtifactItem {
  name: string;
  label: string;
  sha256: string;
  download_url: string;
  preview_kind: ArtifactPreviewKind;
}

export interface StepArtifactGroup {
  step_index: number;
  source_kind: 'aidd' | 'research';
  run_id: string;
  title: string;
  status: string;
  created_at: string;
  artifacts: StepArtifactItem[];
}

export interface SelectedArtifactRef {
  source_kind: 'aidd' | 'research';
  run_id: string;
  filename: string;
  step_index?: number;
  sha256?: string;
}

export interface ArtifactAuditContext {
  conversation_id: string;
  items: Array<{
    source_kind: 'aidd' | 'research';
    run_id: string;
    filename: string;
    sha256: string;
    title: string;
  }>;
  audit_context_markdown: string;
}
