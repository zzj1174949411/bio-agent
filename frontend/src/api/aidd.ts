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
  logp?: number | null;
  tpsa?: number | null;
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
  arch_disagreement?: number | null;
  admet?: {
    herg_prob?: number | null;
    ames_prob?: number | null;
    dili_prob?: number | null;
    cyp_inhib_prob?: number | null;
    log_s?: number | null;
  };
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

export interface AiddSplitMetricRow {
  split: string;
  model: string;
  n: number;
  mae: number;
  rmse: number | null;
  r2: number | null;
  spearman: number | null;
  mean_bias: number | null;
  debiased_mae: number | null;
  bias_to_mae_ratio: number | null;
  out_of_ad_rate: number | null;
}

export interface AiddSourceBiasRow {
  source_group: string;
  model: string;
  n: number;
  mae: number;
  mean_bias: number;
  debiased_mae: number | null;
  bias_to_mae_ratio: number;
  dominant_error_mode: string;
}

export interface AiddSplitEvalReport {
  run_id?: string;
  status: string;
  schema_version: string;
  generated_at: string;
  mode: string;
  split_metrics: AiddSplitMetricRow[];
  architecture_inversion: {
    detected: boolean;
    in_distribution_split?: string;
    in_distribution_best_model: string | null;
    in_distribution_best_mae?: number;
    source_shift_best_model: string | null;
    source_shift_best_mae?: number;
    summary: string;
  };
  source_bias_attribution: AiddSourceBiasRow[];
  evidence_boundary: { deterministic_computation: boolean; note: string };
}

export interface AiddMdComplexRow {
  complex_id: string;
  role: string;
  net_charge: number;
  simulation_ns: number;
  vina_score: number | null;
  protein_bb_rmsd: number | null;
  ligand_rmsd_last_half: number;
  persistent_hbond_count: number;
  dvdw: number;
  deel: number;
  degb: number;
  desurf: number;
  net_polar_kcal: number;
  dg_bind: number;
  audit_flags: string[];
  decision: string;
}

export interface AiddMdAuditReport {
  run_id?: string;
  status: string;
  schema_version: string;
  generated_at: string;
  mode: string;
  complexes: AiddMdComplexRow[];
  evidence_boundary: {
    short_md_warning: boolean;
    omits_conformational_entropy: boolean;
    net_charge_comparability_caution: boolean;
    note: string;
  };
}

export interface AiddPocketAtom {
  id: number;
  x: number;
  y: number;
  z: number;
  element: string;
  name: string;
  resname: string;
  residue: string;
  role: 'ligand' | 'protein';
  hallmark?: boolean;
}

export interface AiddPolarContact {
  protein_atom: number;
  ligand_atom: number;
  protein_residue: string;
  protein_atom_name: string;
  ligand_atom_name: string;
  distance: number;
}

export interface AiddPocket3D {
  pdb_id: string;
  title: string;
  ligand_resname: string;
  provenance: string;
  pdb_text?: string;
  summary: {
    protein_atoms: number;
    ligand_atoms: number;
    pocket_residues: number;
    polar_contacts: number;
  };
  hallmark_residues: string[];
  atoms: AiddPocketAtom[];
  bonds: Array<[number, number]>;
  polar_contacts: AiddPolarContact[];
}
