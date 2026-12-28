"""Deterministic AIDD molecule QC, structural deduplication, Tanimoto AD, and PAINS audit."""

from __future__ import annotations

import csv
import hashlib
import importlib
import io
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
MAX_INLINE_SMILES_CHARS = 1024
MAX_MOLECULE_ID_CHARS = 128
FP_NBITS = 2048

DEMO_ABL1_TRAINING_CSV = (
    "molecule_id,smiles,pic50\n"
    "CHEMBL941_Imatinib,Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,8.10\n"
    "CHEMBL1421_Dasatinib_Ref,Cc1cccc(Cl)c1NC(=O)c1cnc(Nc2cc(C)nc(N3CCN(CCO)CC3)n2)s1,8.95\n"
    "CHEMBL939_Gefitinib_Ref,COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1,6.40\n"
)

DEMO_ABL1_CANDIDATES_CSV = (
    "molecule_id,smiles,predicted_pic50,active_prob,vina_score,redock_rmsd\n"
    "ABL1_IMATINIB_ET,Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,8.15,0.95,-12.4,0.38\n"
    "ABL1_IMATINIB_PR,Cc1ccc(NC(=O)c2ccc(CN3CCN(CCC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,7.88,0.91,-11.7,0.44\n"
    "ABL1_BAD_RMSD,Cc1ccc(NC(=O)c2ccc(CN3CCN(CCCC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,7.62,0.88,-10.9,3.35\n"
    "ABL1_TRAIN_LEAK,CN1CCN(Cc2ccc(C(=O)Nc3ccc(C)c(Nc4nccc(-c5cccnc5)n4)c3)cc2)CC1,8.20,0.97,-13.2,0.34\n"
    "ABL1_DUP_ENTRY,Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,8.15,0.95,-12.4,0.38\n"
    "DRUG_OOD_TRAP,CCCCCCCCCCCC(=O)O,8.42,0.92,-6.1,0.85\n"
    "DRUG_QUINONE_PAINS,O=C1C=CC(=O)C=C1CCc1ccccc1,7.55,0.84,-8.4,0.72\n"
    "DRUG_CATECHOL_PAINS,Oc1c(O)ccc(CCC(=O)O)c1,7.18,0.81,-7.9,0.78\n"
    "DRUG_SALT_MIX,CC(=O)Oc1ccccc1C(=O)O.[Na+],6.10,0.45,-5.8,0.95\n"
    "DRUG_MALFORMED,C1CC(O)N,5.00,0.10,-4.0,1.10\n"
)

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


def _normalize_pains_label(raw_desc: str) -> tuple[str, ...]:
    lowered = raw_desc.lower()
    extras: list[str] = [raw_desc]
    for canonical in ("quinone", "catechol", "rhodanine", "azo", "imine"):
        if lowered.startswith(canonical):
            extras.append(canonical)
    return tuple(extras)


_RDKIT_CACHE: dict[str, Any] | None = None
_RDKIT_UNAVAILABLE = False


def _load_rdkit_bundle() -> dict[str, Any] | None:
    global _RDKIT_CACHE, _RDKIT_UNAVAILABLE
    if _RDKIT_UNAVAILABLE:
        return None
    if _RDKIT_CACHE is not None:
        return _RDKIT_CACHE
    try:
        chem: Any = importlib.import_module("rdkit.Chem")
        crippen: Any = importlib.import_module("rdkit.Chem.Crippen")
        descriptors: Any = importlib.import_module("rdkit.Chem.Descriptors")
        filter_catalog_mod: Any = importlib.import_module("rdkit.Chem.FilterCatalog")
        lipinski: Any = importlib.import_module("rdkit.Chem.Lipinski")
        fp_gen_mod: Any = importlib.import_module("rdkit.Chem.rdFingerprintGenerator")
        mol_desc_mod: Any = importlib.import_module("rdkit.Chem.rdMolDescriptors")
        depictor_mod: Any = importlib.import_module("rdkit.Chem.rdDepictor")
        draw2d_mod: Any = importlib.import_module("rdkit.Chem.Draw.rdMolDraw2D")
    except ImportError:
        _RDKIT_UNAVAILABLE = True
        return None
    params = filter_catalog_mod.FilterCatalogParams()
    params.AddCatalog(filter_catalog_mod.FilterCatalogParams.FilterCatalogs.PAINS)
    _RDKIT_CACHE = {
        "Chem": chem,
        "Crippen": crippen,
        "Descriptors": descriptors,
        "Lipinski": lipinski,
        "rdMolDescriptors": mol_desc_mod,
        "rdDepictor": depictor_mod,
        "rdMolDraw2D": draw2d_mod,
        "pains_catalog": filter_catalog_mod.FilterCatalog(params),
        "morgan_gen": fp_gen_mod.GetMorganGenerator(radius=2, fpSize=FP_NBITS),
    }
    return _RDKIT_CACHE


def _try_parse_with_rdkit(smiles: str) -> ParsedMolecule | None:
    bundle = _load_rdkit_bundle()
    if bundle is None:
        return None
    chem = bundle["Chem"]
    mol = chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit failed to parse SMILES")
    canonical = str(chem.MolToSmiles(mol, canonical=True))
    mw = float(bundle["Descriptors"].MolWt(mol))
    logp = float(bundle["Crippen"].MolLogP(mol))
    hbd = int(bundle["Lipinski"].NumHDonors(mol))
    hba = int(bundle["Lipinski"].NumHAcceptors(mol))
    tpsa = float(bundle["rdMolDescriptors"].CalcTPSA(mol))
    heavy = int(mol.GetNumHeavyAtoms())
    rings = int(bundle["rdMolDescriptors"].CalcNumRings(mol))
    has_carbon = any(int(atom.GetAtomicNum()) == 6 for atom in mol.GetAtoms())
    violations = int(mw > 500.0) + int(logp > 5.0) + int(hbd > 5) + int(hba > 10)
    alert_set: set[str] = set()
    for match in bundle["pains_catalog"].GetMatches(mol):
        alert_set.update(_normalize_pains_label(str(match.GetDescription())))
    try:
        builtin_mol = _parse_with_builtin(canonical)
        alert_set.update(builtin_mol.pains_alerts)
    except ValueError:
        pass
    alerts = tuple(sorted(alert_set))
    bitvect = bundle["morgan_gen"].GetFingerprint(mol)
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


def render_molecule_svg(smiles: str, *, width: int = 320, height: int = 220) -> str:
    """Deterministically render a 2D chemical structure SVG using RDKit."""
    cleaned = smiles.strip()
    if not cleaned or len(cleaned) > MAX_INLINE_SMILES_CHARS or "." in cleaned:
        raise AiddAuditError("AIDD_INVALID_SMILES")
    if not (120 <= width <= 1200 and 100 <= height <= 1000):
        raise AiddAuditError("AIDD_SVG_DIMENSIONS_INVALID")
    bundle = _load_rdkit_bundle()
    if bundle is None:
        raise AiddAuditError("AIDD_RDKIT_UNAVAILABLE")
    mol = bundle["Chem"].MolFromSmiles(cleaned)
    if mol is None:
        raise AiddAuditError("AIDD_INVALID_SMILES")
    bundle["rdDepictor"].Compute2DCoords(mol)
    drawer = bundle["rdMolDraw2D"].MolDraw2DSVG(width, height)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    opts.padding = 0.08
    drawer.DrawMolecule(mol)
    drawer.FinishDrawing()
    return str(drawer.GetDrawingText())


def tanimoto_similarity(fp_a: frozenset[int], fp_b: frozenset[int]) -> float:
    if not fp_a and not fp_b:
        return 1.0
    union = len(fp_a | fp_b)
    if union == 0:
        return 0.0
    return round(len(fp_a & fp_b) / union, 4)


@dataclass(frozen=True)
class TrainingReferenceIndex:
    training_sha256: str | None
    backend: str
    canonical_keys: dict[str, str]
    fingerprints: tuple[tuple[str, frozenset[int]], ...]


def _parse_csv_rows(text: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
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
    return rows


def _parse_sdf_rows(sdf_text: str) -> list[dict[str, str]]:
    """Deterministically parse an SDF molecular library via RDKit into standard audit rows."""
    bundle = _load_rdkit_bundle()
    if bundle is None:
        raise AiddAuditError("AIDD_RDKIT_UNAVAILABLE")
    chem = bundle["Chem"]
    supplier = chem.SDMolSupplier()
    supplier.SetData(sdf_text, sanitize=True, removeHs=True)
    rows: list[dict[str, str]] = []
    for idx, mol in enumerate(supplier, start=1):
        if idx > MAX_MOLECULES:
            raise AiddAuditError("AIDD_ROW_LIMIT_EXCEEDED")
        if mol is None:
            rows.append({"molecule_id": f"SDF_{idx}", "smiles": ""})
            continue
        props = {str(k).lower(): str(v).strip() for k, v in mol.GetPropsAsDict().items()}
        title = str(mol.GetProp("_Name")).strip() if mol.HasProp("_Name") else ""
        mid = (
            title
            or props.get("molecule_id")
            or props.get("chembl_id")
            or props.get("id")
            or f"SDF_{idx}"
        )
        smi = str(chem.MolToSmiles(mol, canonical=True))
        row: dict[str, str] = {"molecule_id": mid[:MAX_MOLECULE_ID_CHARS], "smiles": smi}
        for key in (
            "predicted_pic50",
            "pic50",
            "active_prob",
            "vina_score",
            "redock_rmsd",
            "arch_disagreement",
        ):
            if key in props:
                row[key] = props[key]
        rows.append(row)
    if not rows:
        raise AiddAuditError("AIDD_EMPTY_INPUT")
    return rows


def _read_molecule_csv(path: Path) -> tuple[str, list[dict[str, str]]]:
    resolved = path.resolve(strict=True)
    if path.is_symlink() or not resolved.is_file():
        raise AiddAuditError("AIDD_INPUT_UNREADABLE")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise AiddAuditError("AIDD_INPUT_TOO_LARGE")
    digest = _sha256_file(resolved)
    text = resolved.read_text(encoding="utf-8", errors="replace")
    if resolved.suffix.lower() == ".sdf":
        return digest, _parse_sdf_rows(text)
    return digest, _parse_csv_rows(text)


def _validate_thresholds(
    *,
    in_domain_threshold: float,
    borderline_threshold: float,
    min_heavy_atoms: int,
    max_mw: float,
    max_redock_rmsd: float,
) -> None:
    if (
        not (
            math.isfinite(in_domain_threshold)
            and math.isfinite(borderline_threshold)
            and math.isfinite(max_mw)
            and math.isfinite(max_redock_rmsd)
        )
        or not (0.0 < borderline_threshold <= in_domain_threshold <= 1.0)
        or min_heavy_atoms < 1
        or max_mw <= 0.0
        or max_redock_rmsd <= 0.0
    ):
        raise AiddAuditError("AIDD_THRESHOLDS_INVALID")


def _build_training_index(
    rows: list[dict[str, str]], training_sha256: str | None
) -> TrainingReferenceIndex:
    train_keys: dict[str, str] = {}
    train_fps: list[tuple[str, frozenset[int]]] = []
    backend_used = "builtin_smiles_graph"
    for idx, row in enumerate(rows, start=1):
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
    return TrainingReferenceIndex(
        training_sha256=training_sha256,
        backend=backend_used,
        canonical_keys=train_keys,
        fingerprints=tuple(train_fps),
    )


def load_training_index(training_path: Path | None) -> TrainingReferenceIndex:
    if training_path is None:
        return TrainingReferenceIndex(
            training_sha256=None,
            backend="builtin_smiles_graph",
            canonical_keys={},
            fingerprints=(),
        )
    digest, rows = _read_molecule_csv(training_path)
    return _build_training_index(rows, digest)


def load_training_index_from_csv_text(csv_text: str) -> TrainingReferenceIndex:
    digest = _sha256_bytes(csv_text.encode("utf-8"))
    rows = _parse_csv_rows(csv_text)
    return _build_training_index(rows, digest)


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


def _audit_candidate_rows(
    cand_rows: list[dict[str, str]],
    *,
    candidates_sha: str,
    training_index: TrainingReferenceIndex,
    output_dir: Path | None = None,
    in_domain_threshold: float = 0.40,
    borderline_threshold: float = 0.30,
    min_heavy_atoms: int = 6,
    max_mw: float = 900.0,
    max_redock_rmsd: float = 2.0,
    max_arch_disagreement: float = 0.40,
) -> dict[str, Any]:
    _validate_thresholds(
        in_domain_threshold=in_domain_threshold,
        borderline_threshold=borderline_threshold,
        min_heavy_atoms=min_heavy_atoms,
        max_mw=max_mw,
        max_redock_rmsd=max_redock_rmsd,
    )
    if max_arch_disagreement <= 0:
        raise AiddAuditError("AIDD_THRESHOLDS_INVALID")
    training_sha = training_index.training_sha256
    train_keys = training_index.canonical_keys
    train_fps = training_index.fingerprints
    backend_used = training_index.backend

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
        arch_disagreement = _optional_float(row, "arch_disagreement")
        herg_prob = _optional_float(row, "herg_prob")
        ames_prob = _optional_float(row, "ames_prob")
        dili_prob = _optional_float(row, "dili_prob")
        cyp_inhib_prob = _optional_float(row, "cyp_inhib_prob")
        log_s = _optional_float(row, "log_s")

        base_record: dict[str, Any] = {
            "molecule_id": mid,
            "smiles": smi,
            "canonical_key": None,
            "molecular_weight": None,
            "heavy_atoms": None,
            "hbd": None,
            "hba": None,
            "ring_count": None,
            "logp": None,
            "tpsa": None,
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
            "arch_disagreement": arch_disagreement,
            "admet": {
                "herg_prob": herg_prob,
                "ames_prob": ames_prob,
                "dili_prob": dili_prob,
                "cyp_inhib_prob": cyp_inhib_prob,
                "log_s": log_s,
            },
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
            "logp": mol.logp,
            "tpsa": mol.tpsa,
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
        if ad_tier == "OUT_OF_DOMAIN":
            base_record["audit_flags"].append("OUT_OF_DOMAIN")
            if high_pred:
                base_record["audit_flags"].append("HIGH_SCORE_OUT_OF_DOMAIN_RISK")
        if redock_rmsd is not None and redock_rmsd > max_redock_rmsd:
            base_record["audit_flags"].append("REDOCK_RMSD_FAIL")
        if arch_disagreement is not None and arch_disagreement > max_arch_disagreement:
            base_record["audit_flags"].append("HIGH_ARCH_DISAGREEMENT")
        if herg_prob is not None and herg_prob >= 0.50:
            base_record["audit_flags"].append("ADMET_HERG_RISK")
        if ames_prob is not None and ames_prob >= 0.50:
            base_record["audit_flags"].append("ADMET_AMES_RISK")
        if dili_prob is not None and dili_prob >= 0.50:
            base_record["audit_flags"].append("ADMET_DILI_RISK")
        if cyp_inhib_prob is not None and cyp_inhib_prob >= 0.70:
            base_record["audit_flags"].append("ADMET_CYP_INHIBITION_RISK")
        if log_s is not None and log_s <= -6.0:
            base_record["audit_flags"].append("ADMET_LOW_SOLUBILITY")
        if mol.lipinski_violations > 1:
            base_record["audit_flags"].append("LIPINSKI_GT1_VIOLATION")

        review_flags = {
            "REDOCK_RMSD_FAIL",
            "HIGH_ARCH_DISAGREEMENT",
            "ADMET_HERG_RISK",
            "ADMET_AMES_RISK",
            "ADMET_DILI_RISK",
        }
        if mol.pains_alerts:
            counts["pains_excluded"] += 1
            base_record["audit_flags"].append("PAINS_ALERT")
            base_record["decision"] = "REJECT_PAINS"
        elif ad_tier == "OUT_OF_DOMAIN":
            counts["ood_excluded"] += 1
            base_record["decision"] = "REJECT_OOD"
        elif ad_tier == "BORDERLINE" or any(
            flag in review_flags for flag in base_record["audit_flags"]
        ):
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
            "max_arch_disagreement": max_arch_disagreement,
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
            "smiles",
            "decision",
            "molecular_weight",
            "logp",
            "tpsa",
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
    max_arch_disagreement: float = 0.40,
    training_index: TrainingReferenceIndex | None = None,
) -> dict[str, Any]:
    """Run deterministic molecular QC, deduplication, Tanimoto AD, PAINS, and docking audit."""
    candidates_sha, cand_rows = _read_molecule_csv(candidates_path)
    resolved_index = (
        training_index if training_index is not None else load_training_index(training_path)
    )
    return _audit_candidate_rows(
        cand_rows,
        candidates_sha=candidates_sha,
        training_index=resolved_index,
        output_dir=output_dir,
        in_domain_threshold=in_domain_threshold,
        borderline_threshold=borderline_threshold,
        min_heavy_atoms=min_heavy_atoms,
        max_mw=max_mw,
        max_redock_rmsd=max_redock_rmsd,
        max_arch_disagreement=max_arch_disagreement,
    )


def run_aidd_demo_audit(
    *,
    output_dir: Path | None = None,
    in_domain_threshold: float = 0.40,
    borderline_threshold: float = 0.30,
    min_heavy_atoms: int = 6,
    max_mw: float = 900.0,
    max_redock_rmsd: float = 2.0,
    training_index: TrainingReferenceIndex | None = None,
) -> dict[str, Any]:
    """Audit the built-in 10-molecule ABL1 kinase demo cohort without touching disk inputs."""
    candidates_sha = _sha256_bytes(DEMO_ABL1_CANDIDATES_CSV.encode("utf-8"))
    cand_rows = _parse_csv_rows(DEMO_ABL1_CANDIDATES_CSV)
    resolved_index = (
        training_index
        if training_index is not None
        else load_training_index_from_csv_text(DEMO_ABL1_TRAINING_CSV)
    )
    return _audit_candidate_rows(
        cand_rows,
        candidates_sha=candidates_sha,
        training_index=resolved_index,
        output_dir=output_dir,
        in_domain_threshold=in_domain_threshold,
        borderline_threshold=borderline_threshold,
        min_heavy_atoms=min_heavy_atoms,
        max_mw=max_mw,
        max_redock_rmsd=max_redock_rmsd,
    )


def audit_single_smiles(
    smiles: str,
    *,
    molecule_id: str = "QUERY_MOL",
    training_path: Path | None = None,
    training_index: TrainingReferenceIndex | None = None,
    in_domain_threshold: float = 0.40,
    borderline_threshold: float = 0.30,
    min_heavy_atoms: int = 6,
    max_mw: float = 900.0,
    predicted_pic50: float | None = None,
    active_prob: float | None = None,
    vina_score: float | None = None,
    redock_rmsd: float | None = None,
    max_redock_rmsd: float = 2.0,
    arch_disagreement: float | None = None,
    max_arch_disagreement: float = 0.40,
) -> dict[str, Any]:
    """Audit a single inline SMILES string deterministically in memory."""
    cleaned_smiles = smiles.strip()
    cleaned_id = molecule_id.strip() or "QUERY_MOL"
    if len(cleaned_smiles) > MAX_INLINE_SMILES_CHARS:
        raise AiddAuditError("AIDD_SMILES_TOO_LONG")
    if len(cleaned_id) > MAX_MOLECULE_ID_CHARS:
        raise AiddAuditError("AIDD_MOLECULE_ID_TOO_LONG")
    resolved_index = (
        training_index if training_index is not None else load_training_index(training_path)
    )
    row = {
        "molecule_id": cleaned_id,
        "smiles": cleaned_smiles,
        "predicted_pic50": "" if predicted_pic50 is None else str(predicted_pic50),
        "active_prob": "" if active_prob is None else str(active_prob),
        "vina_score": "" if vina_score is None else str(vina_score),
        "redock_rmsd": "" if redock_rmsd is None else str(redock_rmsd),
        "arch_disagreement": "" if arch_disagreement is None else str(arch_disagreement),
    }
    summary = _audit_candidate_rows(
        [row],
        candidates_sha=_sha256_bytes(cleaned_smiles.encode("utf-8")),
        training_index=resolved_index,
        output_dir=None,
        in_domain_threshold=in_domain_threshold,
        borderline_threshold=borderline_threshold,
        min_heavy_atoms=min_heavy_atoms,
        max_mw=max_mw,
        max_redock_rmsd=max_redock_rmsd,
        max_arch_disagreement=max_arch_disagreement,
    )
    return {
        "status": "completed",
        "schema_version": "aidd-single-audit.v1",
        "chemistry_backend": summary["chemistry_backend"],
        "training_sha256": summary["inputs"]["training_sha256"],
        "thresholds": summary["thresholds"],
        "result": summary["rows"][0],
    }
