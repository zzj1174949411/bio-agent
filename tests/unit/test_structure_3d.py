"""Unit tests for RDKit 2D SVG depiction and deterministic 3D PDB binding-pocket parsing."""

from __future__ import annotations

import pytest

from bioagent.tools.aidd_qc import AiddAuditError, parse_molecule, render_molecule_svg
from bioagent.tools.structure_3d import (
    Structure3DError,
    load_demo_1iep_pocket,
    parse_pdb_pocket,
)

IMATINIB = "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1"


def test_rdkit_backend_active_and_renders_valid_2d_svg() -> None:
    mol = parse_molecule(IMATINIB)
    assert mol.backend == "rdkit"
    assert mol.logp is not None
    assert mol.tpsa is not None

    svg = render_molecule_svg(IMATINIB, width=300, height=200)
    assert "<svg" in svg and "</svg>" in svg

    with pytest.raises(AiddAuditError, match="AIDD_INVALID_SMILES"):
        render_molecule_svg("C1CC(O)N")


def test_load_demo_1iep_pocket_extracts_authentic_hallmark_contacts() -> None:
    pocket = load_demo_1iep_pocket()
    assert pocket["pdb_id"] == "1IEP"
    assert pocket["ligand_resname"] == "STI"
    assert pocket["summary"]["ligand_atoms"] == 37
    assert pocket["summary"]["pocket_residues"] >= 20
    assert len(pocket["bonds"]) >= 35

    contact_residues = {c["protein_residue"] for c in pocket["polar_contacts"]}
    for hallmark in ("GLU286", "THR315", "MET318", "ILE360", "ASP381"):
        assert hallmark in contact_residues


def test_parse_pdb_pocket_rejects_empty_or_atomless_input() -> None:
    with pytest.raises(Structure3DError, match="AIDD_PDB_NO_ATOMS"):
        parse_pdb_pocket("HEADER    EMPTY TEST\nEND\n")
