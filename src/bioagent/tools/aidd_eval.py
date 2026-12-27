"""Deterministic AIDD split evaluation, shift attribution, and MD/MM-GBSA audit."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_EVAL_FILE_BYTES = 64 * 1024 * 1024
MAX_EVAL_ROWS = 500_000

DEMO_ABL1_MD_CSV = (
    "complex_id,role,net_charge,simulation_ns,vina_score,protein_bb_rmsd,"
    "ligand_rmsd_last_half,persistent_hbond_count,dvdw,deel,degb,desurf,dg_bind\n"
    "Imatinib,co_crystal_control,1,3.2,-13.20,1.54,1.00,5,-69.14,-204.86,216.78,-8.72,-65.95\n"
    "Regorafenib,candidate,0,3.2,-12.27,1.18,1.39,3,-57.03,-37.65,48.94,-8.42,-54.17\n"
    "Cabozantinib,candidate,0,3.2,-10.51,1.49,2.34,1,-61.76,-6.04,30.81,-8.14,-45.13\n"
)

# Verified ABL1_OpenCADD 13-fold OOF benchmark summary (1,666 ChEMBL1862 compounds)
_DEMO_ABL1_SPLIT_METRICS: tuple[dict[str, Any], ...] = (
    {
        "split": "random",
        "model": "Morgan3_RF",
        "n": 1666,
        "mae": 0.521,
        "rmse": None,
        "r2": 0.773,
        "spearman": 0.891,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "random",
        "model": "PyTorch_MLP",
        "n": 1666,
        "mae": 0.496,
        "rmse": None,
        "r2": 0.778,
        "spearman": 0.889,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "random",
        "model": "PyTorch_MPNN",
        "n": 1666,
        "mae": 0.570,
        "rmse": None,
        "r2": 0.721,
        "spearman": 0.865,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "random",
        "model": "Ens_RF_MLP_MPNN",
        "n": 1666,
        "mae": 0.498,
        "rmse": None,
        "r2": 0.790,
        "spearman": 0.897,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "scaffold",
        "model": "Morgan3_RF",
        "n": 1666,
        "mae": 0.573,
        "rmse": None,
        "r2": 0.730,
        "spearman": 0.867,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "scaffold",
        "model": "PyTorch_MLP",
        "n": 1666,
        "mae": 0.571,
        "rmse": None,
        "r2": 0.707,
        "spearman": 0.848,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "scaffold",
        "model": "PyTorch_MPNN",
        "n": 1666,
        "mae": 0.614,
        "rmse": None,
        "r2": 0.677,
        "spearman": 0.842,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "scaffold",
        "model": "Ens_RF_MLP_MPNN",
        "n": 1666,
        "mae": 0.546,
        "rmse": None,
        "r2": 0.749,
        "spearman": 0.874,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": None,
    },
    {
        "split": "source",
        "model": "Morgan3_RF",
        "n": 1666,
        "mae": 0.905,
        "rmse": None,
        "r2": 0.369,
        "spearman": 0.647,
        "mean_bias": -0.221,
        "debiased_mae": 0.876,
        "bias_to_mae_ratio": 0.244,
        "out_of_ad_rate": 0.265,
    },
    {
        "split": "source",
        "model": "PyTorch_MLP",
        "n": 1666,
        "mae": 1.169,
        "rmse": None,
        "r2": 0.034,
        "spearman": 0.513,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": 0.265,
    },
    {
        "split": "source",
        "model": "PyTorch_MPNN",
        "n": 1666,
        "mae": 1.119,
        "rmse": None,
        "r2": 0.036,
        "spearman": 0.496,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": 0.265,
    },
    {
        "split": "source",
        "model": "Ens_RF_MLP_MPNN",
        "n": 1666,
        "mae": 0.980,
        "rmse": None,
        "r2": 0.291,
        "spearman": 0.622,
        "mean_bias": None,
        "debiased_mae": None,
        "bias_to_mae_ratio": None,
        "out_of_ad_rate": 0.265,
    },
)

_DEMO_ABL1_SOURCE_GROUPS: tuple[dict[str, Any], ...] = (
    {
        "source_group": "1218",
        "model": "Morgan3_RF",
        "n": 10,
        "mae": 2.543,
        "mean_bias": 2.462,
        "debiased_mae": None,
        "bias_to_mae_ratio": 0.968,
        "dominant_error_mode": "systematic_group_offset",
    },
    {
        "source_group": "1116",
        "model": "Morgan3_RF",
        "n": 18,
        "mae": 2.398,
        "mean_bias": -2.398,
        "debiased_mae": None,
        "bias_to_mae_ratio": 1.000,
        "dominant_error_mode": "systematic_group_offset",
    },
    {
        "source_group": "551",
        "model": "Morgan3_RF",
        "n": 22,
        "mae": 1.816,
        "mean_bias": -1.816,
        "debiased_mae": None,
        "bias_to_mae_ratio": 1.000,
        "dominant_error_mode": "systematic_group_offset",
    },
    {
        "source_group": "550",
        "model": "Morgan3_RF",
        "n": 19,
        "mae": 1.396,
        "mean_bias": 1.396,
        "debiased_mae": None,
        "bias_to_mae_ratio": 1.000,
        "dominant_error_mode": "systematic_group_offset",
    },
    {
        "source_group": "1665",
        "model": "Morgan3_RF",
        "n": 49,
        "mae": 1.469,
        "mean_bias": -1.364,
        "debiased_mae": None,
        "bias_to_mae_ratio": 0.929,
        "dominant_error_mode": "systematic_group_offset",
    },
)


class AiddEvalError(ValueError):
    """Stable deterministic error code for AIDD model and physics evaluation."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _average_ranks(values: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    dx = sum((x - mx) ** 2 for x in xs)
    dy = sum((y - my) ** 2 for y in ys)
    denom = math.sqrt(dx * dy)
    if denom == 0.0:
        return None
    return num / denom


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) < 2:
        return None
    return _pearson(_average_ranks(xs), _average_ranks(ys))


def _regression_metrics(
    y_true: Sequence[float],
    y_pred: Sequence[float],
    tanimotos: Sequence[float | None],
    *,
    ad_threshold: float,
) -> dict[str, Any]:
    n = len(y_true)
    if n == 0:
        raise AiddEvalError("AIDD_EVAL_EMPTY_GROUP")
    residuals = [p - t for t, p in zip(y_true, y_pred, strict=True)]
    mae = sum(abs(r) for r in residuals) / n
    mse = sum(r * r for r in residuals) / n
    rmse = math.sqrt(mse)
    mean_bias = sum(residuals) / n
    debiased_mae = sum(abs(r - mean_bias) for r in residuals) / n
    bias_to_mae = (abs(mean_bias) / mae) if mae > 0 else 0.0

    mean_y = sum(y_true) / n
    ss_tot = sum((t - mean_y) ** 2 for t in y_true)
    r2 = (1.0 - (sum(r * r for r in residuals) / ss_tot)) if ss_tot > 0 else None
    rho = _spearman(y_true, y_pred)

    valid_tan = [t for t in tanimotos if t is not None]
    out_of_ad_rate = (
        round(sum(1 for t in valid_tan if t < ad_threshold) / len(valid_tan), 4)
        if valid_tan
        else None
    )
    return {
        "n": n,
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4) if r2 is not None else None,
        "spearman": round(rho, 4) if rho is not None else None,
        "mean_bias": round(mean_bias, 4),
        "debiased_mae": round(debiased_mae, 4),
        "bias_to_mae_ratio": round(bias_to_mae, 4),
        "out_of_ad_rate": out_of_ad_rate,
    }


def _detect_architecture_inversion(
    split_metrics: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    in_dist_candidates = [
        item for item in split_metrics if str(item["split"]).lower() in {"random", "scaffold"}
    ]
    source_candidates = [
        item for item in split_metrics if str(item["split"]).lower() == "source"
    ]
    if not in_dist_candidates or not source_candidates:
        return {
            "detected": False,
            "in_distribution_best_model": None,
            "source_shift_best_model": None,
            "summary": (
                "Both in-distribution (random/scaffold) and source split metrics are required."
            ),
        }

    # Prefer scaffold when available, otherwise random; rank by lowest MAE then highest R2
    scaffold_rows = [m for m in in_dist_candidates if str(m["split"]).lower() == "scaffold"]
    in_dist_pool = scaffold_rows if scaffold_rows else in_dist_candidates
    in_dist_best = min(
        in_dist_pool,
        key=lambda m: (float(m["mae"]), -(float(m["r2"]) if m["r2"] is not None else -999.0)),
    )
    source_best = min(
        source_candidates,
        key=lambda m: (float(m["mae"]), -(float(m["r2"]) if m["r2"] is not None else -999.0)),
    )
    detected = str(in_dist_best["model"]) != str(source_best["model"])
    return {
        "detected": detected,
        "in_distribution_split": str(in_dist_best["split"]),
        "in_distribution_best_model": str(in_dist_best["model"]),
        "in_distribution_best_mae": in_dist_best["mae"],
        "source_shift_best_model": str(source_best["model"]),
        "source_shift_best_mae": source_best["mae"],
        "summary": (
            f"Architecture inversion detected: {in_dist_best['model']} leads on "
            f"{in_dist_best['split']} split (MAE={in_dist_best['mae']}), whereas "
            f"{source_best['model']} leads under source shift (MAE={source_best['mae']})."
            if detected
            else f"No architecture inversion: {source_best['model']} leads across both regimes."
        ),
    }


def _read_csv_rows(
    path: Path, required_columns: frozenset[str], error_code: str
) -> tuple[str, list[dict[str, str]]]:
    if not path.is_file():
        raise AiddEvalError("AIDD_EVAL_FILE_NOT_FOUND")
    raw = path.read_bytes()
    if len(raw) > MAX_EVAL_FILE_BYTES:
        raise AiddEvalError("AIDD_EVAL_FILE_TOO_LARGE")
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AiddEvalError(error_code)
    normalized = {name.strip().lower() for name in reader.fieldnames if name}
    if not required_columns.issubset(normalized):
        raise AiddEvalError(error_code)
    rows: list[dict[str, str]] = []
    for row in reader:
        cleaned = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in row.items()
        }
        if any(cleaned.values()):
            rows.append(cleaned)
        if len(rows) > MAX_EVAL_ROWS:
            raise AiddEvalError("AIDD_EVAL_TOO_MANY_ROWS")
    if not rows:
        raise AiddEvalError(error_code)
    return _sha256_bytes(raw), rows


def _optional_float(row: dict[str, str], key: str) -> float | None:
    raw = row.get(key, "")
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def _render_split_eval_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# AIDD Model Split Evaluation & Distribution-Shift Attribution Report",
        "",
        f"- **Generated At:** `{report['generated_at']}`",
        f"- **Mode:** `{report['mode']}`",
        f"- **Architecture Inversion:** `{report['architecture_inversion']['summary']}`",
        "",
        "## Split Benchmark Metrics",
        "",
        "| Split | Model | N | MAE | R² | Spearman ρ | Mean Bias | Debiased MAE | Out-of-AD |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in report["split_metrics"]:
        lines.append(
            f"| {item['split']} | {item['model']} | {item['n']} | {item['mae']} | "
            f"{item['r2'] if item['r2'] is not None else '—'} | "
            f"{item['spearman'] if item['spearman'] is not None else '—'} | "
            f"{item['mean_bias'] if item['mean_bias'] is not None else '—'} | "
            f"{item['debiased_mae'] if item['debiased_mae'] is not None else '—'} | "
            f"{item['out_of_ad_rate'] if item['out_of_ad_rate'] is not None else '—'} |"
        )
    if report["source_bias_attribution"]:
        lines.extend([
            "",
            "## Top High-Error Source Groups (Bad Case Attribution)",
            "",
            "| Source Group | Model | N | MAE | Mean Bias | Debiased MAE | |Bias|/MAE | Mode |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ])
        for grp in report["source_bias_attribution"]:
            debiased = grp["debiased_mae"] if grp["debiased_mae"] is not None else "—"
            lines.append(
                f"| {grp['source_group']} | {grp['model']} | {grp['n']} | {grp['mae']} | "
                f"{grp['mean_bias']} | {debiased} | {grp['bias_to_mae_ratio']} | "
                f"`{grp['dominant_error_mode']}` |"
            )
    lines.append("")
    return "\n".join(lines)


def _write_eval_artifacts(
    report: dict[str, Any],
    *,
    output_dir: Path,
    json_name: str,
    md_name: str,
    md_content: str,
    manifest_schema: str,
) -> None:
    out = output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / json_name).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / md_name).write_text(md_content, encoding="utf-8")
    artifacts = {
        json_name: _sha256_file(out / json_name),
        md_name: _sha256_file(out / md_name),
    }
    manifest = {
        "schema_version": manifest_schema,
        "generated_at": report["generated_at"],
        "mode": report["mode"],
        "inputs": report["inputs"],
        "artifacts": artifacts,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_aidd_split_eval(
    oof_predictions_path: Path,
    *,
    output_dir: Path | None = None,
    ad_threshold: float = 0.30,
    min_group_size: int = 10,
    top_k_source_groups: int = 10,
) -> dict[str, Any]:
    """Deterministically evaluate Random/Scaffold/Source OOF predictions and source bias."""
    if not (0.0 < ad_threshold <= 1.0) or min_group_size < 2 or top_k_source_groups < 1:
        raise AiddEvalError("AIDD_EVAL_THRESHOLDS_INVALID")

    input_sha, rows = _read_csv_rows(
        oof_predictions_path,
        frozenset({"split", "model", "y_true", "y_pred"}),
        "AIDD_EVAL_MISSING_COLUMNS",
    )

    grouped: dict[tuple[str, str], list[tuple[float, float, float | None, str]]] = defaultdict(list)
    for row in rows:
        split = row["split"].lower()
        model = row["model"]
        y_true = _optional_float(row, "y_true")
        y_pred = _optional_float(row, "y_pred")
        if not split or not model or y_true is None or y_pred is None:
            continue
        tan = _optional_float(row, "max_tanimoto")
        src_group = row.get("source_group", "")
        grouped[(split, model)].append((y_true, y_pred, tan, src_group))

    if not grouped:
        raise AiddEvalError("AIDD_EVAL_NO_VALID_ROWS")

    split_metrics: list[dict[str, Any]] = []
    for (split, model), items in sorted(grouped.items()):
        metrics = _regression_metrics(
            [it[0] for it in items],
            [it[1] for it in items],
            [it[2] for it in items],
            ad_threshold=ad_threshold,
        )
        split_metrics.append({"split": split, "model": model, **metrics})

    inversion = _detect_architecture_inversion(split_metrics)

    # Attribute source-split error per source_group using the best source-split model
    source_best_model = inversion.get("source_shift_best_model")
    source_buckets: dict[
        tuple[str, str], list[tuple[float, float, float | None]]
    ] = defaultdict(list)
    for (split, model), items in grouped.items():
        if split != "source":
            continue
        if source_best_model and model != source_best_model:
            continue
        for y_t, y_p, tan, src_group in items:
            if src_group:
                source_buckets[(src_group, model)].append((y_t, y_p, tan))

    attribution: list[dict[str, Any]] = []
    for (src_group, model), group_items in source_buckets.items():
        if len(group_items) < min_group_size:
            continue
        m = _regression_metrics(
            [it[0] for it in group_items],
            [it[1] for it in group_items],
            [it[2] for it in group_items],
            ad_threshold=ad_threshold,
        )
        dominant = (
            "systematic_group_offset"
            if float(m["bias_to_mae_ratio"]) >= 0.80
            else "ranking_or_domain_collapse"
        )
        attribution.append({
            "source_group": src_group,
            "model": model,
            "n": m["n"],
            "mae": m["mae"],
            "mean_bias": m["mean_bias"],
            "debiased_mae": m["debiased_mae"],
            "bias_to_mae_ratio": m["bias_to_mae_ratio"],
            "dominant_error_mode": dominant,
        })
    attribution.sort(key=lambda item: float(item["mae"]), reverse=True)

    report: dict[str, Any] = {
        "status": "completed",
        "schema_version": "aidd-split-eval.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": "configured_oof_csv",
        "inputs": {"oof_predictions_sha256": input_sha},
        "thresholds": {
            "ad_threshold": ad_threshold,
            "min_group_size": min_group_size,
        },
        "split_metrics": split_metrics,
        "architecture_inversion": inversion,
        "source_bias_attribution": attribution[:top_k_source_groups],
        "evidence_boundary": {
            "deterministic_computation": True,
            "note": "Metrics computed deterministically from provided OOF predictions CSV.",
        },
    }
    if output_dir is not None:
        _write_eval_artifacts(
            report,
            output_dir=output_dir,
            json_name="aidd_split_eval_summary.json",
            md_name="aidd_split_eval_report.md",
            md_content=_render_split_eval_markdown(report),
            manifest_schema="aidd-split-eval-manifest.v1",
        )
    return report


def run_aidd_split_eval_demo(*, output_dir: Path | None = None) -> dict[str, Any]:
    """Return verified ABL1_OpenCADD 13-fold split benchmark & Source-Split attribution."""
    split_metrics = [dict(item) for item in _DEMO_ABL1_SPLIT_METRICS]
    inversion = _detect_architecture_inversion(split_metrics)
    report: dict[str, Any] = {
        "status": "completed",
        "schema_version": "aidd-split-eval.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": "demo_abl1_opencadd",
        "inputs": {
            "oof_predictions_sha256": None,
            "dataset": "ABL1_CHEMBL1862_1666_verified_summary",
        },
        "thresholds": {"ad_threshold": 0.30, "min_group_size": 10},
        "split_metrics": split_metrics,
        "architecture_inversion": inversion,
        "source_bias_attribution": [dict(item) for item in _DEMO_ABL1_SOURCE_GROUPS],
        "evidence_boundary": {
            "deterministic_computation": True,
            "note": (
                "Verified summary metrics from ABL1_OpenCADD 13-fold benchmark "
                "(1,666 ChEMBL1862 compounds: Random 5-fold, Scaffold 5-fold, Source 3-fold). "
                "Top-5 source groups cover only 118 of 1,666 compounds and were selected by "
                "high MAE (n>=10), so |Bias|/MAE there is selection-biased; aggregate Source-split "
                "|Bias|/MAE is only 0.244 and out-of-AD is 26.5%, so group offsets do not by "
                "themselves explain the overall degradation. Cause (assay offset vs unit error "
                "vs series SAR) is a hypothesis until assay metadata is checked."
            ),
        },
    }
    if output_dir is not None:
        _write_eval_artifacts(
            report,
            output_dir=output_dir,
            json_name="aidd_split_eval_summary.json",
            md_name="aidd_split_eval_report.md",
            md_content=_render_split_eval_markdown(report),
            manifest_schema="aidd-split-eval-manifest.v1",
        )
    return report


def _render_md_audit_markdown(report: dict[str, Any]) -> str:
    eb = report["evidence_boundary"]
    lines = [
        "# AIDD MD Stability & MM-GBSA Physical Audit Report",
        "",
        f"- **Generated At:** `{report['generated_at']}`",
        f"- **Mode:** `{report['mode']}`",
        f"- **Short-MD Boundary (<10 ns):** `{eb['short_md_warning']}`",
        f"- **Net-Charge Comparability Caution:** `{eb['net_charge_comparability_caution']}`",
        f"- **Entropy Omitted (-TΔS):** `{eb['omits_conformational_entropy']}`",
        "",
        (
            "| Complex | Role | Charge | Sim (ns) | Lig RMSD (Å) | H-Bonds | ΔVDW | "
            "Net Polar | ΔG_bind | Decision | Flags |"
        ),
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for row in report["complexes"]:
        lines.append(
            f"| {row['complex_id']} | {row['role']} | {row['net_charge']} | "
            f"{row['simulation_ns']} | "
            f"{row['ligand_rmsd_last_half']} | {row['persistent_hbond_count']} | {row['dvdw']} | "
            f"{row['net_polar_kcal']} | {row['dg_bind']} | `{row['decision']}` | "
            f"{', '.join(row['audit_flags']) or '—'} |"
        )
    lines.append("")
    return "\n".join(lines)


def _audit_md_rows(
    rows: list[dict[str, str]],
    *,
    input_sha: str,
    mode: str,
    output_dir: Path | None,
    max_ligand_rmsd: float,
    min_persistent_hbonds: int,
    max_net_polar_kcal: float,
    short_md_ns_threshold: float,
) -> dict[str, Any]:
    parsed: list[dict[str, Any]] = []
    charges: set[int] = set()
    any_short_md = False

    for row in rows:
        cid = row["complex_id"]
        sim_ns = _optional_float(row, "simulation_ns")
        lig_rmsd = _optional_float(row, "ligand_rmsd_last_half")
        hbonds_raw = _optional_float(row, "persistent_hbond_count")
        dvdw = _optional_float(row, "dvdw")
        deel = _optional_float(row, "deel")
        degb = _optional_float(row, "degb")
        desurf = _optional_float(row, "desurf")
        dg_bind = _optional_float(row, "dg_bind")
        if None in (sim_ns, lig_rmsd, hbonds_raw, dvdw, deel, degb, desurf, dg_bind):
            raise AiddEvalError("AIDD_MD_INVALID_NUMERIC_VALUE")
        assert sim_ns is not None and lig_rmsd is not None and hbonds_raw is not None
        assert dvdw is not None and deel is not None and degb is not None
        assert desurf is not None and dg_bind is not None

        charge_raw = _optional_float(row, "net_charge")
        net_charge = int(round(charge_raw)) if charge_raw is not None else 0
        charges.add(net_charge)
        if sim_ns < short_md_ns_threshold:
            any_short_md = True

        parsed.append({
            "complex_id": cid,
            "role": row.get("role") or "candidate",
            "net_charge": net_charge,
            "simulation_ns": round(sim_ns, 2),
            "vina_score": _optional_float(row, "vina_score"),
            "protein_bb_rmsd": _optional_float(row, "protein_bb_rmsd"),
            "ligand_rmsd_last_half": round(lig_rmsd, 3),
            "persistent_hbond_count": int(round(hbonds_raw)),
            "dvdw": round(dvdw, 2),
            "deel": round(deel, 2),
            "degb": round(degb, 2),
            "desurf": round(desurf, 2),
            "net_polar_kcal": round(deel + degb, 2),
            "dg_bind": round(dg_bind, 2),
        })

    mixed_charges = len(charges) > 1
    audited: list[dict[str, Any]] = []
    for item in parsed:
        flags: list[str] = []
        if item["ligand_rmsd_last_half"] > max_ligand_rmsd:
            flags.append("LIGAND_POSE_DRIFT")
        if item["persistent_hbond_count"] < min_persistent_hbonds:
            flags.append("LOW_HBOND_RETENTION")
        if item["net_polar_kcal"] > max_net_polar_kcal:
            flags.append("HIGH_POLAR_DESOLVATION_PENALTY")
        if mixed_charges and item["net_charge"] != 0:
            flags.append("NET_CHARGE_COMPARABILITY_CAUTION")
        if item["simulation_ns"] < short_md_ns_threshold:
            flags.append("SHORT_MD_BOUNDARY")

        if "LIGAND_POSE_DRIFT" in flags or (
            "HIGH_POLAR_DESOLVATION_PENALTY" in flags and "LOW_HBOND_RETENTION" in flags
        ):
            decision = "FLAG_UNSTABLE_OR_POLAR_LOSS"
        elif "LOW_HBOND_RETENTION" in flags or "HIGH_POLAR_DESOLVATION_PENALTY" in flags:
            decision = "REVIEW_CAUTION"
        else:
            decision = "PASS_STABLE"

        audited.append({**item, "audit_flags": flags, "decision": decision})

    report: dict[str, Any] = {
        "status": "completed",
        "schema_version": "aidd-md-mmpbsa-audit.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "mode": mode,
        "inputs": {"md_summary_sha256": input_sha},
        "thresholds": {
            "max_ligand_rmsd": max_ligand_rmsd,
            "min_persistent_hbonds": min_persistent_hbonds,
            "max_net_polar_kcal": max_net_polar_kcal,
            "short_md_ns_threshold": short_md_ns_threshold,
        },
        "complexes": audited,
        "evidence_boundary": {
            "short_md_warning": any_short_md,
            "omits_conformational_entropy": True,
            "net_charge_comparability_caution": mixed_charges,
            "note": (
                "MM-GBSA single-trajectory enthalpy omits explicit conformational entropy (-TΔS). "
                "Trajectories <10 ns represent short-MD thermal relaxation & polar-retention "
                "checks, not full equilibrium free-energy sampling; compare neutral candidates "
                "separately from net-charged controls. Decision thresholds (ligand RMSD, "
                "H-bond count, net-polar cutoff) are heuristic defaults, not validated cutoffs; "
                "single-trajectory MM-GBSA delta without replicates cannot establish significance."
            ),
        },
    }
    if output_dir is not None:
        _write_eval_artifacts(
            report,
            output_dir=output_dir,
            json_name="aidd_md_audit_summary.json",
            md_name="aidd_md_audit_report.md",
            md_content=_render_md_audit_markdown(report),
            manifest_schema="aidd-md-audit-manifest.v1",
        )
    return report


def audit_md_mmpbsa(
    md_summary_path: Path,
    *,
    output_dir: Path | None = None,
    max_ligand_rmsd: float = 2.0,
    min_persistent_hbonds: int = 2,
    max_net_polar_kcal: float = 18.0,
    short_md_ns_threshold: float = 10.0,
) -> dict[str, Any]:
    """Deterministically audit MD pose stability and MM-GBSA polar/vdW energy balance."""
    if max_ligand_rmsd <= 0 or min_persistent_hbonds < 0 or short_md_ns_threshold <= 0:
        raise AiddEvalError("AIDD_MD_THRESHOLDS_INVALID")
    required = frozenset({
        "complex_id",
        "simulation_ns",
        "ligand_rmsd_last_half",
        "persistent_hbond_count",
        "dvdw",
        "deel",
        "degb",
        "desurf",
        "dg_bind",
    })
    input_sha, rows = _read_csv_rows(md_summary_path, required, "AIDD_MD_MISSING_COLUMNS")
    return _audit_md_rows(
        rows,
        input_sha=input_sha,
        mode="configured_md_csv",
        output_dir=output_dir,
        max_ligand_rmsd=max_ligand_rmsd,
        min_persistent_hbonds=min_persistent_hbonds,
        max_net_polar_kcal=max_net_polar_kcal,
        short_md_ns_threshold=short_md_ns_threshold,
    )


def audit_md_mmpbsa_demo(
    *,
    output_dir: Path | None = None,
    max_ligand_rmsd: float = 2.0,
    min_persistent_hbonds: int = 2,
    max_net_polar_kcal: float = 18.0,
    short_md_ns_threshold: float = 10.0,
) -> dict[str, Any]:
    """Audit the verified ABL1_OpenCADD 3.2 ns Amber 18 MD & MM-GBSA dataset."""
    reader = csv.DictReader(io.StringIO(DEMO_ABL1_MD_CSV))
    rows = [
        {k.strip().lower(): v.strip() for k, v in row.items() if k}
        for row in reader
    ]
    return _audit_md_rows(
        rows,
        input_sha=_sha256_bytes(DEMO_ABL1_MD_CSV.encode("utf-8")),
        mode="demo_abl1_3p2ns_amber18",
        output_dir=output_dir,
        max_ligand_rmsd=max_ligand_rmsd,
        min_persistent_hbonds=min_persistent_hbonds,
        max_net_polar_kcal=max_net_polar_kcal,
        short_md_ns_threshold=short_md_ns_threshold,
    )
