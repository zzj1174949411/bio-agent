## Standard AIDD Candidate Audit Protocol

1. **Input Sanitization**:
   - Reject empty or malformed SMILES, multi-component salt/mixture strings (`.`), and inorganic or non-small-molecule records (`heavy_atoms < 6` or `MW > 900 Da`).
2. **Deduplication & Leakage Check**:
   - Deduplicate internal candidate structures using order-invariant molecular graph hashing / canonical SMILES (`REJECT_DUPLICATE`).
   - Flag any candidate structurally identical to the training set (`REJECT_TRAINING_OVERLAP`).
3. **PAINS & Lipinski Screening**:
   - Screen PAINS / reactive functional groups (`quinone`, `catechol`, `rhodanine`, `michael_acceptor_enone`, `nitro_aromatic`, `acyl_halide`, `aldehyde`, `epoxide`, `hydrazone`).
   - Record Lipinski Rule-of-5 violation counts without silently discarding valid kinase drugs with 1 violation (e.g., MW slightly above 500 Da).
4. **Applicability Domain & Docking Audit**:
   - Compute nearest-neighbor Tanimoto similarity against the reference training set:
     - `IN_DOMAIN`: `max_tanimoto >= 0.40`
     - `BORDERLINE`: `0.30 <= max_tanimoto < 0.40`
     - `OUT_OF_DOMAIN`: `max_tanimoto < 0.30`
   - Flag `HIGH_SCORE_OUT_OF_DOMAIN_RISK` if `predicted_pic50 >= 7.0` or `active_prob >= 0.80` while `OUT_OF_DOMAIN`.
   - Flag `REDOCK_RMSD_FAIL` if cognate redocking `redock_rmsd > 2.0 A`.
