export type AiddDecision =
  | 'RECOMMEND'
  | 'REVIEW_BORDERLINE'
  | 'REJECT_OOD'
  | 'REJECT_PAINS'
  | 'REJECT_DUPLICATE'
  | 'REJECT_TRAINING_OVERLAP'
  | 'REJECT_QC';

export interface AiddCounts {
  input_molecules: number;
  invalid_smiles: number;
  multicomponent_excluded: number;
  non_small_molecule_excluded: number;
  duplicates_excluded: number;
  training_overlap_excluded: number;
  pains_excluded: number;
  ood_excluded: number;
  retained_candidates: number;
  recommended: number;
}

export interface AiddRow {
  molecule_id: string;
  smiles: string;
  canonical_key: string | null;
  molecular_weight: number | null;
  heavy_atoms: number | null;
  hbd: number | null;
  hba: number | null;
  ring_count: number | null;
  lipinski_violations: number | null;
  pains_clean: boolean | null;
  pains_alerts: string[];
  duplicate_of: string | null;
  in_training_set: boolean;
  nearest_train_id: string | null;
  max_tanimoto: number | null;
  applicability_domain: string;
  predicted_pic50: number | null;
  active_prob: number | null;
  vina_score: number | null;
  redock_rmsd: number | null;
  audit_flags: string[];
  decision: AiddDecision;
}

export interface AiddRunSummary {
  run_id: string;
  label: string;
  generated_at: string;
  chemistry_backend: string;
  counts: AiddCounts;
}

export interface AiddAuditRun extends AiddRunSummary {
  schema_version: string;
  thresholds: {
    in_domain_tanimoto: number;
    borderline_tanimoto: number;
    min_heavy_atoms: number;
    max_mw: number;
    max_redock_rmsd: number;
  };
  inputs: {
    candidates_sha256: string;
    training_sha256: string | null;
  };
  rows: AiddRow[];
}
