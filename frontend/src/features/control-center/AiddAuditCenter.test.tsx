import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import type { ApiClient } from '../../api/client';
import { AiddAuditCenter } from './AiddAuditCenter';

const demoRun = {
  run_id: 'demo-run-001',
  label: 'ABL1 Kinase Curated Demo',
  schema_version: 'aidd-audit.v1',
  generated_at: '2026-12-07T11:00:00Z',
  chemistry_backend: 'builtin_smiles_graph',
  thresholds: {
    in_domain_tanimoto: 0.4,
    borderline_tanimoto: 0.3,
    min_heavy_atoms: 6,
    max_mw: 900,
    max_redock_rmsd: 2.0,
  },
  inputs: {
    candidates_sha256: 'a'.repeat(64),
    training_sha256: 'b'.repeat(64),
  },
  counts: {
    input_molecules: 3,
    invalid_smiles: 0,
    multicomponent_excluded: 0,
    non_small_molecule_excluded: 0,
    duplicates_excluded: 0,
    training_overlap_excluded: 0,
    pains_excluded: 1,
    ood_excluded: 1,
    retained_candidates: 3,
    recommended: 1,
  },
  rows: [
    {
      molecule_id: 'ABL1_HIT_1',
      smiles: 'Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1',
      canonical_key: 'k1',
      molecular_weight: 507.6,
      heavy_atoms: 38,
      hbd: 2,
      hba: 7,
      ring_count: 5,
      lipinski_violations: 1,
      pains_clean: true,
      pains_alerts: [],
      duplicate_of: null,
      in_training_set: false,
      nearest_train_id: 'CHEMBL941',
      max_tanimoto: 0.859,
      applicability_domain: 'IN_DOMAIN',
      predicted_pic50: 7.9,
      active_prob: 0.92,
      vina_score: -11.8,
      redock_rmsd: 0.42,
      audit_flags: [],
      decision: 'RECOMMEND',
    },
    {
      molecule_id: 'OOD_TRAP',
      smiles: 'CCCCCCCCCCCC(=O)O',
      canonical_key: 'k2',
      molecular_weight: 200.3,
      heavy_atoms: 14,
      hbd: 1,
      hba: 2,
      ring_count: 0,
      lipinski_violations: 0,
      pains_clean: true,
      pains_alerts: [],
      duplicate_of: null,
      in_training_set: false,
      nearest_train_id: 'CHEMBL941',
      max_tanimoto: 0.061,
      applicability_domain: 'OUT_OF_DOMAIN',
      predicted_pic50: 8.4,
      active_prob: 0.91,
      vina_score: -6.2,
      redock_rmsd: 0.9,
      audit_flags: ['HIGH_SCORE_OUT_OF_DOMAIN_RISK'],
      decision: 'REJECT_OOD',
    },
    {
      molecule_id: 'QUINONE_PAINS',
      smiles: 'O=C1C=CC(=O)C=C1CCc1ccccc1',
      canonical_key: 'k3',
      molecular_weight: 212.2,
      heavy_atoms: 16,
      hbd: 0,
      hba: 2,
      ring_count: 2,
      lipinski_violations: 0,
      pains_clean: false,
      pains_alerts: ['quinone'],
      duplicate_of: null,
      in_training_set: false,
      nearest_train_id: 'CHEMBL941',
      max_tanimoto: 0.115,
      applicability_domain: 'OUT_OF_DOMAIN',
      predicted_pic50: 7.5,
      active_prob: 0.85,
      vina_score: -8.5,
      redock_rmsd: 0.7,
      audit_flags: ['HIGH_SCORE_OUT_OF_DOMAIN_RISK', 'PAINS_ALERT'],
      decision: 'REJECT_PAINS',
    },
  ],
};

test('runs ABL1 demo audit, renders funnel, filters candidates, and opens detail inspector', async () => {
  const api = {
    bootstrap: vi.fn().mockResolvedValue(undefined),
    aiddRuns: vi.fn().mockResolvedValue({ items: [] }),
    aiddRun: vi.fn().mockResolvedValue(demoRun),
    runAiddDemo: vi.fn().mockResolvedValue(demoRun),
    runAiddUpload: vi.fn().mockResolvedValue(demoRun),
    aiddArtifactUrl: (id: string, name: string) => `/api/v1/control-center/aidd/runs/${id}/artifacts/${name}`,
  } as unknown as ApiClient;

  render(<AiddAuditCenter api={api} />);
  fireEvent.click(await screen.findByRole('button', { name: /运行 ABL1 激酶示例审计/ }));

  await waitFor(() => expect(screen.getAllByText('ABL1_HIT_1').length).toBeGreaterThan(0));
  expect(screen.getByText(/builtin_smiles_graph/)).toBeTruthy();
  expect(screen.getByText('OOD_TRAP')).toBeTruthy();
  expect(screen.getByText('QUINONE_PAINS')).toBeTruthy();

  // Filter to only RECOMMENDED candidates
  fireEvent.click(screen.getByRole('button', { name: /推荐候选/ }));
  expect(screen.getAllByText('ABL1_HIT_1').length).toBeGreaterThan(0);
  expect(screen.queryByText('OOD_TRAP')).toBeNull();

  // Switch back to All and inspect OOD_TRAP detail
  fireEvent.click(screen.getByRole('button', { name: /全部/ }));
  fireEvent.click(screen.getByText('OOD_TRAP'));
  expect((await screen.findAllByText(/HIGH_SCORE_OUT_OF_DOMAIN_RISK/)).length).toBeGreaterThan(0);
});
