"""Deterministic AIDD molecule QC, structural deduplication, Tanimoto AD, and PAINS audit."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_MOLECULES = 50_000
FP_NBITS = 2048

_ATOMIC_WEIGHTS: dict[str, float] = {
    "H": 1.008,
    "B": 10.81,
    "C": 12.011,
    "N": 14.007,
    "O": 15.999,
    "F": 18.998,
    "Na": 22.990,
    "Mg": 24.305,
    "Si": 28.085,
    "P": 30.974,
    "S": 32.06,
    "Cl": 35.45,
    "K": 39.098,
    "Ca": 40.078,
    "Fe": 55.845,
    "Zn": 65.38,
    "Se": 78.971,
    "Br": 79.904,
    "I": 126.904,
    "Pt": 195.084,
}
_ORGANIC_VALENCES: dict[str, tuple[int, ...]] = {
    "B": (3,),
    "C": (4,),
    "N": (3, 5),
    "O": (2,),
    "P": (3, 5),
    "S": (2, 4, 6),
    "F": (1,),
    "Cl": (1,),
    "Br": (1,),
    "I": (1,),
}
_HALOGENS = frozenset({"F", "Cl", "Br", "I"})
_BRACKET_RE = re.compile(
    r"^(?:\d+)?([A-Z][a-z]?|[bcnops])(?:@@?)?(?:H(\d*))?(?:([+-])(\d*|[+-]*))?(?::\d+)?$"
)


class AiddAuditError(ValueError):
    """Stable deterministic error code for AIDD molecular auditing."""


@dataclass(frozen=True)
class _Atom:
    symbol: str
    aromatic: bool
    explicit_h: int | None
    charge: int


@dataclass(frozen=True)
class ParsedMolecule:
    backend: str
    canonical_key: str
    canonical_smiles: str
    molecular_weight: float
    heavy_atoms: int
    hbd: int
    hba: int
    ring_count: int
    has_carbon: bool
    logp: float | None
    tpsa: float | None
    lipinski_violations: int
    pains_alerts: tuple[str, ...]
    fingerprint: frozenset[int]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_bracket_atom(token: str) -> _Atom:
    match = _BRACKET_RE.fullmatch(token)
    if match is None:
        raise ValueError("invalid bracket atom")
    raw_sym, h_str, sign, mag = match.groups()
    aromatic = raw_sym.islower()
    symbol = raw_sym.capitalize() if aromatic else raw_sym
    if symbol not in _ATOMIC_WEIGHTS:
        raise ValueError(f"unsupported element {symbol}")
    if "H" in token[len(raw_sym) :]:
        explicit_h = 1 if (h_str is None or h_str == "") else int(h_str)
    else:
        explicit_h = 0
    charge = 0
    if sign:
        if not mag:
            charge = 1 if sign == "+" else -1
        elif mag.isdigit():
            charge = int(mag) * (1 if sign == "+" else -1)
        elif all(ch == sign for ch in mag):
            charge = (1 + len(mag)) * (1 if sign == "+" else -1)
        else:
            raise ValueError("invalid formal charge")
    return _Atom(symbol=symbol, aromatic=aromatic, explicit_h=explicit_h, charge=charge)


def _parse_smiles_graph(smiles: str) -> tuple[list[_Atom], list[list[tuple[int, int]]]]:
    if not smiles or any(ch.isspace() for ch in smiles):
        raise ValueError("empty or whitespace SMILES")
    atoms: list[_Atom] = []
    adj: list[list[tuple[int, int]]] = []
    stack: list[int] = []
    rings: dict[int, tuple[int, int | None]] = {}
    prev_idx: int | None = None
    pending_bond: int | None = None
    i = 0
    n = len(smiles)

    def add_bond(u: int, v: int, explicit_order: int | None) -> None:
        if u == v:
            raise ValueError("self-loop bond")
        if any(nbr == v for nbr, _ in adj[u]):
            raise ValueError("duplicate bond")
        if explicit_order is not None:
            order = explicit_order
        elif atoms[u].aromatic and atoms[v].aromatic:
            order = 4
        else:
            order = 1
        adj[u].append((v, order))
        adj[v].append((u, order))

    while i < n:
        ch = smiles[i]
        if ch in "-=#:/\\":
            if pending_bond is not None:
                raise ValueError("consecutive bond symbols")
            pending_bond = {"-": 1, "=": 2, "#": 3, ":": 4, "/": 1, "\\": 1}[ch]
            i += 1
            continue
        if ch == "(":
            if prev_idx is None or pending_bond is not None:
                raise ValueError("misplaced branch start")
            stack.append(prev_idx)
            i += 1
            continue
        if ch == ")":
            if not stack or pending_bond is not None:
                raise ValueError("unbalanced branch close")
            prev_idx = stack.pop()
            i += 1
            continue
        if ch.isdigit() or ch == "%":
            if prev_idx is None:
                raise ValueError("ring digit without preceding atom")
            if ch == "%":
                if i + 2 >= n or not smiles[i + 1 : i + 3].isdigit():
                    raise ValueError("invalid two-digit ring closure")
                rnum = int(smiles[i + 1 : i + 3])
                i += 3
            else:
                rnum = int(ch)
                i += 1
            if rnum in rings:
                other_idx, open_bond = rings.pop(rnum)
                if open_bond is not None and pending_bond is not None and open_bond != pending_bond:
                    raise ValueError("conflicting ring closure bond orders")
                add_bond(other_idx, prev_idx, pending_bond or open_bond)
            else:
                rings[rnum] = (prev_idx, pending_bond)
            pending_bond = None
            continue
        if ch == "[":
            close = smiles.find("]", i + 1)
            if close == -1:
                raise ValueError("unclosed atom bracket")
            atom = _parse_bracket_atom(smiles[i + 1 : close])
            i = close + 1
        elif ch in "BCNOPSFIbcnops":
            if ch == "C" and i + 1 < n and smiles[i + 1] == "l":
                atom = _Atom(symbol="Cl", aromatic=False, explicit_h=None, charge=0)
                i += 2
            elif ch == "B" and i + 1 < n and smiles[i + 1] == "r":
                atom = _Atom(symbol="Br", aromatic=False, explicit_h=None, charge=0)
                i += 2
            else:
                aromatic = ch.islower()
                atom = _Atom(
                    symbol=ch.upper() if aromatic else ch,
                    aromatic=aromatic,
                    explicit_h=None,
                    charge=0,
                )
                i += 1
        else:
            raise ValueError(f"unexpected SMILES token: {ch!r}")

        idx = len(atoms)
        atoms.append(atom)
        adj.append([])
        if prev_idx is not None:
            add_bond(prev_idx, idx, pending_bond)
        pending_bond = None
        prev_idx = idx

    if stack or rings or pending_bond is not None or not atoms:
        raise ValueError("incomplete SMILES structure")
    return atoms, adj


def _atom_total_h(atom: _Atom, bonds: list[tuple[int, int]]) -> int:
    if atom.explicit_h is not None:
        return atom.explicit_h
    valences = _ORGANIC_VALENCES.get(atom.symbol)
    if not valences:
        return 0
    if atom.aromatic:
        order_sum = sum(1 if bo == 4 else bo for _, bo in bonds)
        # Aromatic ring contributes ~1 extra pi bond on C/N/P/S/O
        used = order_sum + (1 if any(bo == 4 for _, bo in bonds) else 0)
        if atom.symbol == "C":
            return max(0, 4 - used)
        if atom.symbol == "N":
            return 0
        return 0
    order_sum = sum(bo for _, bo in bonds)
    for target in valences:
        if target >= order_sum:
            return target - order_sum
    return 0


def _detect_graph_pains(
    atoms: list[_Atom], adj: list[list[tuple[int, int]]], total_hs: list[int]
) -> tuple[str, ...]:
    alerts: set[str] = set()
    n = len(atoms)

    def has_terminal_oxo(u: int) -> bool:
        return any(
            atoms[v].symbol == "O" and bo == 2 and len(adj[v]) == 1 for v, bo in adj[u]
        )

    def has_oh(u: int) -> bool:
        return any(
            atoms[v].symbol == "O" and bo == 1 and len(adj[v]) == 1 and total_hs[v] >= 1
            for v, bo in adj[u]
        )

    # 1. Catechol: two adjacent aromatic carbons each carrying a phenolic -OH
    for u in range(n):
        if atoms[u].symbol == "C" and atoms[u].aromatic and has_oh(u):
            for v, bo in adj[u]:
                if bo == 4 and atoms[v].symbol == "C" and atoms[v].aromatic and has_oh(v):
                    alerts.add("catechol")

    # 2. Acyl halide, Aldehyde, Nitro-aromatic, Michael acceptor enone, Hydrazone
    for u in range(n):
        sym = atoms[u].symbol
        if sym == "C" and not atoms[u].aromatic and has_terminal_oxo(u):
            if any(atoms[v].symbol in _HALOGENS and bo == 1 for v, bo in adj[u]):
                alerts.add("acyl_halide")
            if total_hs[u] >= 1 and any(atoms[v].symbol == "C" and bo == 1 for v, bo in adj[u]):
                alerts.add("aldehyde")
            for v, bo in adj[u]:
                if (
                    bo == 1
                    and atoms[v].symbol == "C"
                    and not atoms[v].aromatic
                    and any(
                        w != u and atoms[w].symbol == "C" and not atoms[w].aromatic and bo2 == 2
                        for w, bo2 in adj[v]
                    )
                ):
                    alerts.add("michael_acceptor_enone")
        if sym == "N":
            term_o = [v for v, _ in adj[u] if atoms[v].symbol == "O" and len(adj[v]) == 1]
            arom_c = [v for v, _ in adj[u] if atoms[v].symbol == "C" and atoms[v].aromatic]
            if len(term_o) >= 2 and arom_c:
                alerts.add("nitro_aromatic")
            if any(atoms[v].symbol == "N" and bo == 1 for v, bo in adj[u]) and any(
                atoms[w].symbol == "C" and bo2 == 2 for w, bo2 in adj[u]
            ):
                alerts.add("hydrazone")

    # 3. Epoxide (3-membered C-C-O ring)
    for u in range(n):
        if atoms[u].symbol == "O" and len(adj[u]) == 2:
            v1, v2 = adj[u][0][0], adj[u][1][0]
            if (
                atoms[v1].symbol == "C"
                and atoms[v2].symbol == "C"
                and any(nbr == v2 for nbr, _ in adj[v1])
            ):
                alerts.add("epoxide")

    # 4. Quinone: 6-membered carbon ring with 2 carbonyls and >= 2 C=C double bonds
    carbonyl_c = [
        u
        for u in range(n)
        if atoms[u].symbol == "C" and not atoms[u].aromatic and has_terminal_oxo(u)
    ]
    if len(carbonyl_c) >= 2:
        c_set = set(carbonyl_c)
        for start in carbonyl_c:
            # Bounded DFS for simple 6-cycles of carbons
            stack_dfs: list[tuple[int, list[int], int]] = [(start, [start], 0)]
            while stack_dfs:
                curr, path, dbl = stack_dfs.pop()
                if len(path) == 6:
                    for nbr, bo in adj[curr]:
                        if nbr == start:
                            total_dbl = dbl + (1 if bo == 2 else 0)
                            carb_in_ring = [node for node in path if node in c_set]
                            if len(carb_in_ring) >= 2 and total_dbl >= 2:
                                alerts.add("quinone")
                    continue
                for nbr, bo in adj[curr]:
                    if (
                        nbr not in path
                        and atoms[nbr].symbol == "C"
                        and not atoms[nbr].aromatic
                        and bo in {1, 2}
                    ):
                        stack_dfs.append((nbr, [*path, nbr], dbl + (1 if bo == 2 else 0)))

    # 5. Rhodanine: 5-membered ring containing S, N, C=O, and C=S
    s_atoms = [u for u in range(n) if atoms[u].symbol == "S" and len(adj[u]) == 2]
    for s_idx in s_atoms:
        stack_r: list[tuple[int, list[int]]] = [(s_idx, [s_idx])]
        while stack_r:
            curr, path = stack_r.pop()
            if len(path) == 5:
                if any(nbr == s_idx for nbr, _ in adj[curr]):
                    syms = {atoms[x].symbol for x in path}
                    has_co = any(has_terminal_oxo(x) for x in path)
                    has_cs = any(
                        any(
                            atoms[v].symbol == "S" and bo == 2 and len(adj[v]) == 1
                            for v, bo in adj[x]
                        )
                        for x in path
                    )
                    if {"S", "N", "C"} <= syms and has_co and has_cs:
                        alerts.add("rhodanine")
                continue
            for nbr, _ in adj[curr]:
                if nbr not in path:
                    stack_r.append((nbr, [*path, nbr]))

    return tuple(sorted(alerts))


def _wl_fingerprint_and_key(
    atoms: list[_Atom], adj: list[list[tuple[int, int]]], total_hs: list[int]
) -> tuple[frozenset[int], str]:
    colors = [
        hashlib.blake2b(
            f"{a.symbol}|{int(a.aromatic)}|{len(adj[i])}|{total_hs[i]}|{a.charge}|"
            f"{','.join(str(bo) for _, bo in sorted(adj[i], key=lambda x: x[1]))}".encode(),
            digest_size=8,
        ).hexdigest()
        for i, a in enumerate(atoms)
    ]
    bits: set[int] = set()
    for r in range(6):
        if r <= 2:
            for c in colors:
                raw_int = int(hashlib.blake2b(f"r{r}:{c}".encode(), digest_size=4).hexdigest(), 16)
                bits.add(raw_int % FP_NBITS)
        next_colors: list[str] = []
        for u in range(len(atoms)):
            nbr_sig = ",".join(sorted(f"{bo}:{colors[v]}" for v, bo in adj[u]))
            next_colors.append(
                hashlib.blake2b(f"{colors[u]}|[{nbr_sig}]".encode(), digest_size=8).hexdigest()
            )
        colors = next_colors

    formula = Counter(a.symbol for a in atoms)
    formula_str = "".join(f"{el}{formula[el]}" for el in sorted(formula))
    key_payload = f"{formula_str}|H{sum(total_hs)}|{'|'.join(sorted(colors))}"
    canonical_key = hashlib.sha256(key_payload.encode("ascii")).hexdigest()
    return frozenset(bits), canonical_key


def _parse_with_builtin(smiles: str) -> ParsedMolecule:
    atoms, adj = _parse_smiles_graph(smiles)
    total_hs = [_atom_total_h(a, adj[i]) for i, a in enumerate(atoms)]
    heavy_atoms = sum(1 for a in atoms if a.symbol != "H")
    mw = sum(_ATOMIC_WEIGHTS[a.symbol] for a in atoms) + sum(total_hs) * _ATOMIC_WEIGHTS["H"]
    hbd = sum(
        total_hs[i]
        for i, a in enumerate(atoms)
        if a.symbol in {"N", "O"} and total_hs[i] > 0
    )
    hba = sum(1 for a in atoms if a.symbol in {"N", "O"})
    edge_count = sum(len(nbrs) for nbrs in adj) // 2
    ring_count = max(0, edge_count - len(atoms) + 1)
    has_carbon = any(a.symbol == "C" for a in atoms)
    lipinski_violations = int(mw > 500.0) + int(hbd > 5) + int(hba > 10)
    pains = _detect_graph_pains(atoms, adj, total_hs)
    fp, canonical_key = _wl_fingerprint_and_key(atoms, adj, total_hs)
    return ParsedMolecule(
        backend="builtin_smiles_graph",
        canonical_key=canonical_key,
        canonical_smiles=smiles.strip(),
        molecular_weight=round(mw, 3),
        heavy_atoms=heavy_atoms,
        hbd=hbd,
        hba=hba,
        ring_count=ring_count,
        has_carbon=has_carbon,
        logp=None,
        tpsa=None,
        lipinski_violations=lipinski_violations,
        pains_alerts=pains,
        fingerprint=fp,
    )


def _try_parse_with_rdkit(smiles: str) -> ParsedMolecule | None:
    try:
        from rdkit import Chem  # type: ignore[import-not-found]
        from rdkit.Chem import (  # type: ignore[import-not-found]
            AllChem,
            Crippen,
            Descriptors,
            FilterCatalog,
            Lipinski,
            rdMolDescriptors,
        )
    except ImportError:
        return None
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit failed to parse SMILES")
    canonical = Chem.MolToSmiles(mol, canonical=True)
    mw = float(Descriptors.MolWt(mol))
    logp = float(Crippen.MolLogP(mol))
    hbd = int(Lipinski.NumHDonors(mol))
    hba = int(Lipinski.NumHAcceptors(mol))
    tpsa = float(rdMolDescriptors.CalcTPSA(mol))
    heavy = int(mol.GetNumHeavyAtoms())
    rings = int(rdMolDescriptors.CalcNumRings(mol))
    has_carbon = any(atom.GetAtomicNum() == 6 for atom in mol.GetAtoms())
    violations = int(mw > 500.0) + int(logp > 5.0) + int(hbd > 5) + int(hba > 10)
    params = FilterCatalog.FilterCatalogParams()
    params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.PAINS)
    catalog = FilterCatalog.FilterCatalog(params)
    alerts = tuple(
        sorted({str(match.GetDescription()) for match in catalog.GetMatches(mol)})
    )
    bitvect = AllChem.GetMorganFingerprintAsBitVect(mol, 2, nBits=FP_NBITS)
    fp = frozenset(int(idx) for idx in bitvect.GetOnBits())
    return ParsedMolecule(
        backend="rdkit",
        canonical_key=_sha256_bytes(canonical.encode("utf-8")),
        canonical_smiles=canonical,
        molecular_weight=round(mw, 3),
        heavy_atoms=heavy,
        hbd=hbd,
        hba=hba,
        ring_count=rings,
        has_carbon=has_carbon,
        logp=round(logp, 3),
        tpsa=round(tpsa, 3),
        lipinski_violations=violations,
        pains_alerts=alerts,
        fingerprint=fp,
    )


def parse_molecule(smiles: str) -> ParsedMolecule:
    rdkit_mol = _try_parse_with_rdkit(smiles)
    if rdkit_mol is not None:
        return rdkit_mol
    return _parse_with_builtin(smiles)


def tanimoto_similarity(fp_a: frozenset[int], fp_b: frozenset[int]) -> float:
    if not fp_a and not fp_b:
        return 1.0
    union = len(fp_a | fp_b)
    if union == 0:
        return 0.0
    return round(len(fp_a & fp_b) / union, 4)


def _read_molecule_csv(path: Path) -> tuple[str, list[dict[str, str]]]:
    resolved = path.resolve(strict=True)
    if path.is_symlink() or not resolved.is_file():
        raise AiddAuditError("AIDD_INPUT_UNREADABLE")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise AiddAuditError("AIDD_INPUT_TOO_LARGE")
    digest = _sha256_file(resolved)
    with resolved.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        if "smiles" not in fields:
            raise AiddAuditError("AIDD_SMILES_COLUMN_REQUIRED")
        rows: list[dict[str, str]] = []
        for idx, row in enumerate(reader, start=1):
            if idx > MAX_MOLECULES:
                raise AiddAuditError("AIDD_ROW_LIMIT_EXCEEDED")
            rows.append({k: (v or "").strip() for k, v in row.items() if k is not None})
    if not rows:
        raise AiddAuditError("AIDD_EMPTY_INPUT")
    return digest, rows


def _optional_float(row: dict[str, str], key: str) -> float | None:
    raw = row.get(key, "")
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _render_aidd_markdown(summary: dict[str, Any]) -> str:
    counts = summary["counts"]
    lines = [
        "# AIDD Molecular QC & Applicability Domain Audit Report",
        "",
        f"- **Generated At (UTC)**: `{summary['generated_at']}`",
        f"- **Chemistry Backend**: `{summary['chemistry_backend']}`",
        f"- **Input Candidates**: {counts['input_molecules']} -> "
        f"**Recommended**: **{counts['recommended']}**",
        "",
        "## 1. Filtering & Audit Funnel",
        "",
        "| Stage / Outcome | Count |",
        "| :--- | :---: |",
        f"| Input Molecules | {counts['input_molecules']} |",
        f"| Invalid SMILES Excluded | {counts['invalid_smiles']} |",
        f"| Multi-Component / Salt Excluded | {counts['multicomponent_excluded']} |",
        f"| Non-Small-Molecule Excluded | {counts['non_small_molecule_excluded']} |",
        f"| Internal Structural Duplicates Excluded | {counts['duplicates_excluded']} |",
        f"| Training-Set Structural Overlap Excluded | {counts['training_overlap_excluded']} |",
        f"| PAINS Alert Excluded | {counts['pains_excluded']} |",
        f"| Out-of-Domain (AD) Excluded | {counts['ood_excluded']} |",
        f"| Recommended Candidates | **{counts['recommended']}** |",
        "",
        "## 2. Candidate Decisions",
        "",
        "| Molecule ID | Decision | MW | PAINS Clean | Max Tanimoto | AD Tier | Audit Flags |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for row in summary["rows"]:
        tanimoto = "-" if row["max_tanimoto"] is None else f"{row['max_tanimoto']:.3f}"
        mw_str = "-" if row["molecular_weight"] is None else f"{row['molecular_weight']:.1f}"
        flags = ", ".join(row["audit_flags"]) if row["audit_flags"] else "-"
        lines.append(
            f"| `{row['molecule_id']}` | `{row['decision']}` | {mw_str} | "
            f"{row['pains_clean']} | {tanimoto} | `{row['applicability_domain']}` | {flags} |"
        )

    lines.extend([
        "",
        "## 3. Evidence Boundary",
        "",
        f"> Deterministic audit executed with `{summary['chemistry_backend']}` backend. "
        "No LLM guessing was used for structure validation, deduplication, Tanimoto AD, "
        "or PAINS screening. High-score Out-of-Domain candidates and redocking RMSD > 2.0 A "
        "are explicitly flagged for human review.",
        "",
    ])
    return "\n".join(lines)


def run_aidd_audit(
    candidates_path: Path,
    *,
    training_path: Path | None = None,
    output_dir: Path | None = None,
    in_domain_threshold: float = 0.40,
    borderline_threshold: float = 0.30,
    min_heavy_atoms: int = 6,
    max_mw: float = 900.0,
    max_redock_rmsd: float = 2.0,
) -> dict[str, Any]:
    """Run deterministic molecular QC, deduplication, Tanimoto AD, PAINS, and docking audit."""
    candidates_sha, cand_rows = _read_molecule_csv(candidates_path)
    training_sha: str | None = None
    train_keys: dict[str, str] = {}
    train_fps: list[tuple[str, frozenset[int]]] = []
    backend_used = "builtin_smiles_graph"

    if training_path is not None:
        training_sha, train_rows = _read_molecule_csv(training_path)
        for idx, row in enumerate(train_rows, start=1):
            tid = row.get("molecule_id") or row.get("id") or f"TRAIN_{idx}"
            smi = row["smiles"]
            if not smi or "." in smi:
                continue
            try:
                parsed = parse_molecule(smi)
            except ValueError:
                continue
            backend_used = parsed.backend
            train_keys.setdefault(parsed.canonical_key, tid)
            train_fps.append((tid, parsed.fingerprint))

    seen_candidates: dict[str, str] = {}
    audited_rows: list[dict[str, Any]] = []
    counts = {
        "input_molecules": len(cand_rows),
        "invalid_smiles": 0,
        "multicomponent_excluded": 0,
        "non_small_molecule_excluded": 0,
        "duplicates_excluded": 0,
        "training_overlap_excluded": 0,
        "pains_excluded": 0,
        "ood_excluded": 0,
        "retained_candidates": 0,
        "recommended": 0,
    }

    for idx, row in enumerate(cand_rows, start=1):
        mid = row.get("molecule_id") or row.get("id") or f"CAND_{idx}"
        smi = row["smiles"]
        pred_pic50 = _optional_float(row, "predicted_pic50")
        active_prob = _optional_float(row, "active_prob")
        vina_score = _optional_float(row, "vina_score")
        redock_rmsd = _optional_float(row, "redock_rmsd")

        base_record: dict[str, Any] = {
            "molecule_id": mid,
            "smiles": smi,
            "canonical_key": None,
            "molecular_weight": None,
            "heavy_atoms": None,
            "hbd": None,
            "hba": None,
            "ring_count": None,
            "lipinski_violations": None,
            "pains_clean": None,
            "pains_alerts": [],
            "duplicate_of": None,
            "in_training_set": False,
            "nearest_train_id": None,
            "max_tanimoto": None,
            "applicability_domain": "UNAVAILABLE",
            "predicted_pic50": pred_pic50,
            "active_prob": active_prob,
            "vina_score": vina_score,
            "redock_rmsd": redock_rmsd,
            "audit_flags": [],
            "decision": "REJECT_QC",
        }

        if not smi:
            counts["invalid_smiles"] += 1
            base_record["audit_flags"].append("EMPTY_SMILES")
            audited_rows.append(base_record)
            continue
        if "." in smi:
            counts["multicomponent_excluded"] += 1
            base_record["audit_flags"].append("MULTICOMPONENT_MIXTURE")
            audited_rows.append(base_record)
            continue
        try:
            mol = parse_molecule(smi)
        except ValueError:
            counts["invalid_smiles"] += 1
            base_record["audit_flags"].append("INVALID_SMILES")
            audited_rows.append(base_record)
            continue

        backend_used = mol.backend
        base_record.update({
            "canonical_key": mol.canonical_key,
            "molecular_weight": mol.molecular_weight,
            "heavy_atoms": mol.heavy_atoms,
            "hbd": mol.hbd,
            "hba": mol.hba,
            "ring_count": mol.ring_count,
            "lipinski_violations": mol.lipinski_violations,
            "pains_clean": len(mol.pains_alerts) == 0,
            "pains_alerts": list(mol.pains_alerts),
        })

        if (
            not mol.has_carbon
            or mol.heavy_atoms < min_heavy_atoms
            or mol.molecular_weight > max_mw
        ):
            counts["non_small_molecule_excluded"] += 1
            base_record["audit_flags"].append("NON_SMALL_MOLECULE")
            audited_rows.append(base_record)
            continue

        if mol.canonical_key in seen_candidates:
            counts["duplicates_excluded"] += 1
            base_record["duplicate_of"] = seen_candidates[mol.canonical_key]
            base_record["audit_flags"].append("STRUCTURAL_DUPLICATE")
            base_record["decision"] = "REJECT_DUPLICATE"
            audited_rows.append(base_record)
            continue
        seen_candidates[mol.canonical_key] = mid

        if mol.canonical_key in train_keys:
            counts["training_overlap_excluded"] += 1
            base_record["in_training_set"] = True
            base_record["nearest_train_id"] = train_keys[mol.canonical_key]
            base_record["max_tanimoto"] = 1.0
            base_record["applicability_domain"] = "TRAINING_OVERLAP"
            base_record["audit_flags"].append("TRAINING_SET_LEAKAGE")
            base_record["decision"] = "REJECT_TRAINING_OVERLAP"
            audited_rows.append(base_record)
            continue

        counts["retained_candidates"] += 1
        if train_fps:
            best_tid, best_sim = max(
                ((tid, tanimoto_similarity(mol.fingerprint, fp)) for tid, fp in train_fps),
                key=lambda item: item[1],
            )
            base_record["nearest_train_id"] = best_tid
            base_record["max_tanimoto"] = best_sim
            if best_sim >= in_domain_threshold:
                ad_tier = "IN_DOMAIN"
            elif best_sim >= borderline_threshold:
                ad_tier = "BORDERLINE"
            else:
                ad_tier = "OUT_OF_DOMAIN"
            base_record["applicability_domain"] = ad_tier
        else:
            ad_tier = "NO_REFERENCE_SET"
            base_record["applicability_domain"] = ad_tier

        high_pred = (pred_pic50 is not None and pred_pic50 >= 7.0) or (
            active_prob is not None and active_prob >= 0.8
        )
        if ad_tier == "OUT_OF_DOMAIN" and high_pred:
            base_record["audit_flags"].append("HIGH_SCORE_OUT_OF_DOMAIN_RISK")
        if redock_rmsd is not None and redock_rmsd > max_redock_rmsd:
            base_record["audit_flags"].append("REDOCK_RMSD_FAIL")
        if mol.lipinski_violations > 1:
            base_record["audit_flags"].append("LIPINSKI_GT1_VIOLATION")

        if mol.pains_alerts:
            counts["pains_excluded"] += 1
            base_record["audit_flags"].append("PAINS_ALERT")
            base_record["decision"] = "REJECT_PAINS"
        elif ad_tier == "OUT_OF_DOMAIN":
            counts["ood_excluded"] += 1
            base_record["decision"] = "REJECT_OOD"
        elif "REDOCK_RMSD_FAIL" in base_record["audit_flags"] or ad_tier == "BORDERLINE":
            base_record["decision"] = "REVIEW_BORDERLINE"
        else:
            counts["recommended"] += 1
            base_record["decision"] = "RECOMMEND"

        audited_rows.append(base_record)

    summary: dict[str, Any] = {
        "schema_version": "aidd-audit.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "chemistry_backend": backend_used,
        "thresholds": {
            "in_domain_tanimoto": in_domain_threshold,
            "borderline_tanimoto": borderline_threshold,
            "min_heavy_atoms": min_heavy_atoms,
            "max_mw": max_mw,
            "max_redock_rmsd": max_redock_rmsd,
        },
        "inputs": {
            "candidates_sha256": candidates_sha,
            "training_sha256": training_sha,
        },
        "counts": counts,
        "rows": audited_rows,
    }

    if output_dir is not None:
        out = output_dir.resolve()
        out.mkdir(parents=True, exist_ok=True)
        csv_path = out / "aidd_audit_results.csv"
        fieldnames = [
            "molecule_id",
            "decision",
            "molecular_weight",
            "heavy_atoms",
            "hbd",
            "hba",
            "ring_count",
            "lipinski_violations",
            "pains_clean",
            "pains_alerts",
            "duplicate_of",
            "in_training_set",
            "nearest_train_id",
            "max_tanimoto",
            "applicability_domain",
            "predicted_pic50",
            "active_prob",
            "vina_score",
            "redock_rmsd",
            "audit_flags",
        ]
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for r in audited_rows:
                writer.writerow({
                    **{k: r.get(k) for k in fieldnames},
                    "pains_alerts": ";".join(r["pains_alerts"]),
                    "audit_flags": ";".join(r["audit_flags"]),
                })
        summary_path = out / "aidd_audit_summary.json"
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        report_path = out / "aidd_audit_report.md"
        report_path.write_text(_render_aidd_markdown(summary), encoding="utf-8")

        artifacts = {
            name: _sha256_file(out / name)
            for name in (
                "aidd_audit_results.csv",
                "aidd_audit_summary.json",
                "aidd_audit_report.md",
            )
        }
        manifest = {
            "schema_version": "aidd-audit-manifest.v1",
            "generated_at": summary["generated_at"],
            "chemistry_backend": backend_used,
            "inputs": summary["inputs"],
            "counts": counts,
            "artifacts": artifacts,
        }
        (out / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return summary
