---
name: aidd-molecule-audit
description: Deterministic molecular QC, structural deduplication, nearest-neighbor Tanimoto applicability domain, PAINS filtering, and docking RMSD audit for AIDD candidate libraries.
allowed_tools:
  - aidd_molecule_audit
  - aidd_audit_smiles
  - aidd_eval_splits
  - aidd_audit_md_mmpbsa
  - read_context_record
---

# AIDD Molecular QC & Applicability Domain Audit Skill

Use this Skill whenever auditing a virtual screening or drug-repurposing candidate library (such as an approved-drug library scored against a kinase target like ABL1).

## Core Guardrails

1. **Deterministic Chemistry Only**: Never let an LLM guess molecular weight, structural overlap, PAINS status, or Tanimoto similarity from raw SMILES text. Always invoke the deterministic `aidd_molecule_audit` tool.
2. **Prevent Data Leakage**: Always check structural-level overlap against the reference training set before ranking candidates.
3. **Applicability Domain Gate**: Never recommend a high-scoring candidate whose nearest-neighbor Tanimoto similarity falls into `OUT_OF_DOMAIN` (`< 0.30`) without explicit human review.
4. **Evidence Boundary**: Always report the exact `chemistry_backend` (`rdkit` vs. `builtin_smiles_graph`), verify SHA-256 checksums recorded in `manifest.json`, flag cross-architecture disagreement (`> 0.40`) or ADMET risks (`hERG`/`Ames`/`DILI`) for human review, and never inflate short-MD (`< 10 ns`) thermal checks or entropy-omitted MM-GBSA enthalpies into clinical claims.

<!-- bioagent:include protocol.md -->
