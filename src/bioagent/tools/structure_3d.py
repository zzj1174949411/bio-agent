"""Deterministic 3D protein-ligand binding pocket PDB parser and polar-contact analyzer."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

MAX_PDB_BYTES = 16 * 1024 * 1024
MAX_POCKET_ATOMS = 4000

_WATER_AND_IONS = frozenset({
    "HOH",
    "WAT",
    "SOL",
    "NA",
    "CL",
    "K",
    "MG",
    "CA",
    "ZN",
    "MN",
    "SO4",
    "PO4",
    "GOL",
    "EDO",
})
_POLAR_ELEMENTS = frozenset({"N", "O", "S", "F"})
_COVALENT_RADII: dict[str, float] = {
    "H": 0.31,
    "C": 0.76,
    "N": 0.71,
    "O": 0.66,
    "F": 0.57,
    "P": 1.07,
    "S": 1.05,
    "CL": 1.02,
    "BR": 1.20,
    "I": 1.39,
    "B": 0.84,
}
_ABL1_HALLMARKS = frozenset({
    "GLU286",
    "THR315",
    "MET318",
    "ILE360",
    "ASP381",
    "PHE382",
})


class Structure3DError(ValueError):
    """Stable deterministic error code for 3D structure parsing."""


def _infer_element(atom_name: str, element_col: str) -> str:
    cleaned = element_col.strip().upper()
    if cleaned and cleaned.isalpha():
        return cleaned
    letters = "".join(ch for ch in atom_name.strip() if ch.isalpha()).upper()
    if not letters:
        return "C"
    if len(letters) >= 2 and letters[:2] in {"CL", "BR", "FE", "ZN", "MG", "CA", "NA"}:
        return letters[:2]
    return letters[0]


def parse_pdb_pocket(
    pdb_text: str,
    *,
    pdb_id: str = "CUSTOM",
    title: str = "Protein-Ligand Binding Pocket",
    provenance: str = "Deterministic PDB atomic coordinate extraction",
    cutoff_angstrom: float = 5.0,
    hbond_cutoff: float = 3.5,
) -> dict[str, Any]:
    """Parse a PDB complex, isolate pocket residues around the ligand, and measure H-bonds."""
    if not (1.5 <= cutoff_angstrom <= 15.0) or not (1.8 <= hbond_cutoff <= 5.0):
        raise Structure3DError("AIDD_PDB_THRESHOLDS_INVALID")

    raw_protein: list[dict[str, Any]] = []
    het_by_group: dict[tuple[str, str, int], list[dict[str, Any]]] = {}

    for line in pdb_text.splitlines():
        rec = line[:6].strip()
        if rec not in {"ATOM", "HETATM"} or len(line) < 54:
            continue
        alt_loc = line[16:17]
        if alt_loc not in {" ", "", "A", "1"}:
            continue
        atom_name = line[12:16].strip()
        resname = line[17:20].strip().upper()
        chain = line[21:22].strip() or "A"
        try:
            resseq = int(line[22:26].strip())
            x = float(line[30:38])
            y = float(line[38:46])
            z = float(line[46:54])
        except ValueError:
            continue
        elem = _infer_element(atom_name, line[76:78] if len(line) >= 78 else "")
        if elem == "H":
            continue
        atom_entry = {
            "x": round(x, 3),
            "y": round(y, 3),
            "z": round(z, 3),
            "element": elem,
            "name": atom_name,
            "resname": resname,
            "chain": chain,
            "resseq": resseq,
            "residue": f"{resname}{resseq}",
        }
        if rec == "ATOM":
            raw_protein.append(atom_entry)
        elif resname not in _WATER_AND_IONS:
            het_by_group.setdefault((chain, resname, resseq), []).append(atom_entry)

    if not raw_protein and not het_by_group:
        raise Structure3DError("AIDD_PDB_NO_ATOMS")

    # Select largest organic/non-water HETATM group as primary ligand (if present)
    ligand_atoms: list[dict[str, Any]] = []
    ligand_resname = "NONE"
    if het_by_group:
        best_key, best_group = max(het_by_group.items(), key=lambda item: len(item[1]))
        ligand_resname = best_key[1]
        ligand_atoms = best_group

    if ligand_atoms and raw_protein:
        lig_pts = [(a["x"], a["y"], a["z"]) for a in ligand_atoms]
        pocket_res_keys = {
            (a["chain"], a["resseq"])
            for a in raw_protein
            if any(
                math.dist((a["x"], a["y"], a["z"]), lp) <= cutoff_angstrom for lp in lig_pts
            )
        }
        protein_atoms = [
            a for a in raw_protein if (a["chain"], a["resseq"]) in pocket_res_keys
        ]
    else:
        protein_atoms = raw_protein[:MAX_POCKET_ATOMS]

    total_count = len(protein_atoms) + len(ligand_atoms)
    if total_count == 0:
        raise Structure3DError("AIDD_PDB_NO_ATOMS")
    if total_count > MAX_POCKET_ATOMS:
        protein_atoms = protein_atoms[: max(0, MAX_POCKET_ATOMS - len(ligand_atoms))]

    atoms: list[dict[str, Any]] = []
    for a in ligand_atoms:
        atoms.append({
            "id": len(atoms),
            "x": a["x"],
            "y": a["y"],
            "z": a["z"],
            "element": a["element"],
            "name": a["name"],
            "resname": a["resname"],
            "residue": a["resname"],
            "role": "ligand",
            "hallmark": False,
        })
    lig_count = len(atoms)
    for a in protein_atoms:
        res_label = a["residue"]
        atoms.append({
            "id": len(atoms),
            "x": a["x"],
            "y": a["y"],
            "z": a["z"],
            "element": a["element"],
            "name": a["name"],
            "resname": a["resname"],
            "residue": res_label,
            "role": "protein",
            "hallmark": res_label in _ABL1_HALLMARKS,
        })

    # Covalent bonds within ligand and within same/adjacent protein residues
    bonds: list[list[int]] = []
    n_atoms = len(atoms)
    for i in range(n_atoms):
        ai = atoms[i]
        ri = _COVALENT_RADII.get(ai["element"], 0.77)
        for j in range(i + 1, n_atoms):
            aj = atoms[j]
            if ai["role"] != aj["role"]:
                continue
            if (
                ai["role"] == "protein"
                and ai["residue"] != aj["residue"]
                and {ai["name"], aj["name"]} != {"C", "N"}
            ):
                continue
            rj = _COVALENT_RADII.get(aj["element"], 0.77)
            d = math.dist((ai["x"], ai["y"], ai["z"]), (aj["x"], aj["y"], aj["z"]))
            if 0.4 <= d <= (ri + rj + 0.42):
                bonds.append([i, j])

    # Polar contacts / H-bond candidates between protein and ligand
    polar_contacts: list[dict[str, Any]] = []
    for l_idx in range(lig_count):
        la = atoms[l_idx]
        if la["element"] not in _POLAR_ELEMENTS:
            continue
        for p_idx in range(lig_count, n_atoms):
            pa = atoms[p_idx]
            if pa["element"] not in _POLAR_ELEMENTS:
                continue
            d = math.dist((la["x"], la["y"], la["z"]), (pa["x"], pa["y"], pa["z"]))
            if 2.2 <= d <= hbond_cutoff:
                polar_contacts.append({
                    "protein_atom": p_idx,
                    "ligand_atom": l_idx,
                    "protein_residue": pa["residue"],
                    "protein_atom_name": pa["name"],
                    "ligand_atom_name": la["name"],
                    "distance": round(d, 2),
                })
    polar_contacts.sort(key=lambda item: float(item["distance"]))

    pocket_residues = sorted({a["residue"] for a in atoms if a["role"] == "protein"})
    hallmarks_present = [r for r in pocket_residues if r in _ABL1_HALLMARKS]

    # Preserve authentic pocket PDB lines (bounded) for WebGL 3Dmol.js Cartoon/Surface rendering
    keep_residues = set(pocket_residues)
    kept_pdb_lines: list[str] = []
    for line in pdb_text.splitlines():
        rec = line[:6].strip()
        if rec == "ATOM" and len(line) >= 26:
            rname = line[17:20].strip().upper()
            rseq = line[22:26].strip()
            if f"{rname}{rseq}" in keep_residues:
                kept_pdb_lines.append(line.rstrip())
        elif rec == "HETATM" and len(line) >= 20:
            if line[17:20].strip().upper() == ligand_resname:
                kept_pdb_lines.append(line.rstrip())
        if len(kept_pdb_lines) >= 6000:
            break

    return {
        "pdb_id": pdb_id,
        "title": title,
        "ligand_resname": ligand_resname,
        "provenance": provenance,
        "pdb_text": "\n".join(kept_pdb_lines),
        "summary": {
            "protein_atoms": n_atoms - lig_count,
            "ligand_atoms": lig_count,
            "pocket_residues": len(pocket_residues),
            "polar_contacts": len(polar_contacts),
        },
        "hallmark_residues": hallmarks_present,
        "atoms": atoms,
        "bonds": bonds,
        "polar_contacts": polar_contacts,
    }


def load_demo_1iep_pocket() -> dict[str, Any]:
    """Load the bundled crystallographic RCSB PDB 1IEP (ABL1 DFG-out + STI Imatinib) pocket."""
    asset = Path(__file__).resolve().parent / "data" / "1iep_pocket_chainA.pdb"
    if not asset.is_file():
        raise Structure3DError("AIDD_DEMO_POCKET_MISSING")
    return parse_pdb_pocket(
        asset.read_text(encoding="utf-8"),
        pdb_id="1IEP",
        title="Human ABL1 Kinase Domain (DFG-out) + Co-crystal Imatinib (STI)",
        provenance=(
            "Official RCSB PDB 1IEP Chain A crystallographic coordinates "
            "(Nagar et al., Cancer Res. 2002, 62, 4236-4243; 4.5 Å binding pocket)."
        ),
        cutoff_angstrom=5.0,
        hbond_cutoff=3.5,
    )
