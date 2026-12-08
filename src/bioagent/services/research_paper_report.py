"""Compare independently computed paper outputs and publish offline figure viewers."""

from __future__ import annotations

import base64
import csv
import json
import math
import re
from hashlib import sha256
from html import escape
from pathlib import Path
from typing import Any

from pydantic import JsonValue

from bioagent.services.research_papers import PaperCheck, PaperDefinition

INTERACTIVE_FILES = {"interactive-md.html", "interactive-mds.html"}
DATA_ARTIFACTS = {
    "samples.csv", "historical-annotations.csv", "design.csv", "contrasts.csv",
    "voom-expression.csv", "de-summary.csv", "figure-comparisons.json",
}
VIEW_SCRIPT = "paper-views.js"

_STYLE = (
    "body{font:16px/1.55 system-ui,sans-serif;color:#222c3c;margin:2rem auto;"
    "max-width:1100px;padding:0 1rem}h1,h2{line-height:1.25}h1{font-size:1.9rem}"
    "img{width:min(100%,780px);display:block;border:1px solid #cdd6e0}"
    "figure{margin:1rem 0}summary{cursor:pointer}table{border-collapse:collapse;max-width:100%}"
    "td,th{border-bottom:1px solid #cdd6e0;text-align:left;padding:.4rem .65rem;"
    "overflow-wrap:anywhere}section{margin:1.4rem 0;padding-top:1rem;border-top:1px solid #cdd6e0}"
    "code{overflow-wrap:anywhere}a{color:#195597}li{margin:.35rem 0}"
    ".plots{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));"
    "gap:1rem}canvas{display:block;width:100%;max-width:660px;height:auto;border:1px solid #cdd6e0}"
    "label{display:inline-flex;gap:.35rem;align-items:center;margin:.4rem .7rem .4rem 0}"
    "input,select,button{font:inherit}.scroll{overflow-x:auto}.toolbar{display:flex;flex-wrap:wrap;"
    "align-items:center;gap:.6rem}button[data-selected=true]{font-weight:bold;color:#174f86}"
    "button progress{display:block;width:7rem;height:.75rem;accent-color:#285e9d}"
)


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("Invalid paper artifact data")
    return value


def _same_printed(value: float, published: float, digits: int) -> bool:
    if published == 0:
        return value == 0
    exponent = math.floor(math.log10(abs(published))) - digits + 1
    return abs(value - published) <= .5001 * 10.0**exponent


def _label(value: object) -> str:
    return "" if value is None or value in ("NA", "null") else str(value)


def _md_comparison(prepared: dict[str, Any], calculated: dict[str, Any]) -> dict[str, JsonValue]:
    original = prepared["md"]
    cells = prepared["md_samples"]
    sample_order = [cells["Sample"].index(sample["sample_id"]) for sample in calculated["samples"]]
    if [cells["Group"][i] for i in sample_order] != [s["group"] for s in calculated["samples"]]:
        raise ValueError("Author MD groups differ from the study configuration")
    indices = {gene: i for i, gene in enumerate(original["ENTREZID"])}
    if set(indices) != {row["feature_id"] for row in calculated["rows"]}:
        raise ValueError("Author MD and computed Entrez IDs differ")
    coord = pvalue = fdr = counts = symbols = chromosome = 0
    for row, raw in zip(calculated["rows"], calculated["raw_counts"], strict=True):
        gene = row["feature_id"]
        i = indices[gene]
        coord += not _same_printed(row["logFC"], original["logFC"][i], 4)
        coord += not _same_printed(row["AveExpr"], original["logCPM"][i], 4)
        pvalue += not _same_printed(row["PValue"], original["PValue"][i], 4)
        fdr += not _same_printed(row["FDR"], original["Adj.PValue"][i], 4)
        symbols += _label(row["symbol"]) != _label(original["SYMBOL"][i])
        chromosome += _label(row["chromosome"]) != _label(original["TXCHROM"][i])
        counts += sum(
            not _same_printed(observed, cells[f"X{gene}"][index], 4)
            for observed, index in zip(raw, sample_order, strict=True)
        )
    return {
        "md_coordinate_mismatches": coord, "md_pvalue_mismatches": pvalue,
        "md_fdr_mismatches": fdr, "md_count_mismatches": counts,
        "online_symbol_differences": symbols, "online_chromosome_differences": chromosome,
    }


def _mds_comparison(prepared: dict[str, Any], calculated: dict[str, Any]) -> dict[str, JsonValue]:
    original = prepared["mds"]
    samples = calculated["scores"]
    if [row["group"] for row in samples] != original["group"] or (
        [row["lane"] for row in samples] != original["lane"]
    ):
        raise ValueError("Author MDS sample design differs from the study configuration")
    errors = []
    mismatches = 0
    for dimension in range(1, 9):
        key = f"dim{dimension}"
        pairs = list(zip(samples, original[key], strict=True))
        signed = {
            sign: max(abs(sign * row[key] - value) for row, value in pairs) for sign in (-1, 1)
        }
        sign = min(signed, key=lambda choice: signed[choice])
        errors.append(signed[sign])
        mismatches += sum(
            not _same_printed(sign * row[key], value, 4) for row, value in pairs
        )
    proportions = calculated["dimensions"][:8]
    return {
        "mds_all_error": max(errors),
        "mds_coordinate_mismatches": mismatches,
        "mds_variance_error": max(abs(a["proportion"] - b) for a, b in zip(
            proportions, prepared["variance"]["eigen"], strict=True,
        )),
    }


def _static_mds_anchors(rows: list[dict[str, Any]]) -> dict[str, JsonValue]:
    samples = {row["sample_id"]: row for row in rows}
    basal = samples["purep53"]
    top = samples["10_6_5_11"]
    low = samples["JMS9-P7c"]
    other = samples["JMS9-P8c"]
    signs = (
        math.copysign(1, basal["dim1"]),
        math.copysign(1, top["dim2"]),
        -math.copysign(1, low["dim3"]),
        math.copysign(1, low["dim4"]),
    )
    return {
        "pdf_mds_group_anchors": [
            signs[0] * top["dim1"], signs[1] * top["dim2"],
            signs[0] * low["dim1"], signs[1] * low["dim2"], abs(basal["dim1"]),
        ],
        "pdf_mds_lane_anchors": [
            signs[2] * low["dim3"], signs[3] * low["dim4"],
            signs[2] * other["dim3"], signs[3] * other["dim4"],
        ],
    }


def _camera_mismatches(directory: Path, paper: PaperDefinition) -> int:
    with (directory / "camera.csv").open(encoding="utf-8", newline="") as stream:
        rows: dict[str, list[dict[str, str]]] = {}
        for row in csv.DictReader(stream):
            rows.setdefault(row["contrast"], []).append(row)
    mismatch = 0
    ranks: dict[str, int] = {}
    for expected in paper.camera_reference:
        rank = ranks.get(expected.contrast, 0)
        calculated = rows[expected.contrast][rank]
        ranks[expected.contrast] = rank + 1
        mismatch += (
            calculated["gene_set"] != expected.set
            or int(calculated["NGenes"]) != expected.genes
            or calculated["Direction"] != expected.direction
            or not _same_printed(float(calculated["PValue"]), expected.pvalue, 3)
            or not _same_printed(float(calculated["FDR"]), expected.fdr, 3)
        )
    return mismatch


def _matches(observed: JsonValue, expected: JsonValue, tolerance: float) -> bool:
    if isinstance(expected, list):
        return isinstance(observed, list) and len(observed) == len(expected) and all(
            _matches(x, y, tolerance) for x, y in zip(observed, expected, strict=True)
        )
    if isinstance(expected, int | float) and not isinstance(expected, bool):
        return isinstance(observed, int | float) and not isinstance(observed, bool) and (
            math.isclose(observed, expected, abs_tol=tolerance, rel_tol=0)
        )
    return type(observed) is type(expected) and observed == expected


def _check(observed: JsonValue, check: PaperCheck) -> bool:
    if check.range is not None:
        low, high = check.range
        return isinstance(observed, int | float) and not isinstance(observed, bool) and (
            low <= observed <= high
        )
    return _matches(observed, check.expected, check.tolerance)


def _interactive(directory: Path, figures: dict[str, Any], script: str) -> None:
    script_hash = base64.b64encode(sha256(script.encode()).digest()).decode()
    policy = f"default-src 'none'; script-src 'sha256-{script_hash}'; style-src 'unsafe-inline'"
    for kind, title in (("md", "Mean-difference explorer"), ("mds", "MDS explorer")):
        serialized = json.dumps(figures[kind], ensure_ascii=False, allow_nan=False)
        data = serialized.replace("<", "\\u003c")
        content = (
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<meta name="paper-script-hash" content="{script_hash}">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{title}</title><style>{_STYLE}</style>"
            f'<main data-view="{kind}"><h1>{title}</h1><div id="viewer"></div></main>'
            f'<script id="figure-data" type="application/json">{data}</script>'
            f"<script>{script}</script></html>"
        )
        (directory / f"interactive-{kind}.html").write_bytes(content.encode())


def paper_artifact_policy(path: Path) -> str:
    if path.name in INTERACTIVE_FILES:
        with path.open("rb") as file:
            metadata = file.read(256)
        match = re.search(rb'name="paper-script-hash" content="([a-zA-Z0-9+/]{43}=)"', metadata)
        if match is not None:
            script_hash = match.group(1).decode()
            return (
                f"default-src 'none'; script-src 'sha256-{script_hash}'; "
                "style-src 'unsafe-inline'; base-uri 'none'"
            )
    return "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'"


def publish_paper(
    directory: Path, paper: PaperDefinition, summary: dict[str, JsonValue],
    script_path: Path,
) -> None:
    original = _read_json(directory / "paper_reference.json")
    computed = _read_json(directory / "paper-view-data.json")
    summary.update(_md_comparison(original, computed["md"]))
    summary.update(_mds_comparison(original, computed["mds"]))
    summary.update(_static_mds_anchors(computed["mds_static"]))
    summary["camera_top_mismatches"] = _camera_mismatches(directory, paper)
    low_high = {"LP": (10.5, 11.15), "ML": (9.7, 10.55), "Basal": (5.15, 6.05)}
    clu = summary["clu_sample_log_cpm"]
    if not isinstance(clu, list):
        raise ValueError("Missing Clu sample values")
    summary["clu_groups_match"] = all(
        _check(value, PaperCheck(metric="clu", range=low_high[sample.group]))
        for sample, value in zip(paper.samples, clu, strict=True)
    )

    records: list[dict[str, JsonValue]] = []
    for target in paper.targets:
        checks: list[dict[str, JsonValue]] = [
            {**rule.model_dump(mode="json"), "observed": summary[rule.metric],
             "matches": _check(summary[rule.metric], rule)}
            for rule in target.checks
        ]
        check_values: list[JsonValue] = list(checks)
        records.append({
            "id": target.id, "title": target.label, "reference": target.reference,
            "page": target.page, "method": target.method,
            "status": "matched" if all(check["matches"] for check in checks) else "different",
            "artifacts": list(target.artifacts),
            "checks": check_values,
        })
    matched = sum(record["status"] == "matched" for record in records)
    summary["paper_targets"] = len(records)
    summary["matched_targets"] = matched
    summary["paper_judgment"] = "matched" if matched == len(records) else "different"
    summary["figure_comparisons"] = [dict(record) for record in records]
    (directory / "analysis_summary.json").write_text(json.dumps(
        summary, ensure_ascii=False, indent=2,
    ), encoding="utf-8")
    (directory / "figure-comparisons.json").write_text(json.dumps(
        {"doi": paper.doi, "version": paper.version, "targets": records}, ensure_ascii=False,
        indent=2,
    ), encoding="utf-8")
    _interactive(directory, computed, script_path.read_bytes().decode())


def paper_report(directory: Path, paper: PaperDefinition, summary: dict[str, JsonValue]) -> str:
    targets = summary["figure_comparisons"]
    if not isinstance(targets, list):
        raise ValueError("Missing paper comparisons")
    sections = []
    for target, result in zip(paper.targets, targets, strict=True):
        if not isinstance(result, dict) or not isinstance(result["checks"], list):
            raise ValueError("Missing target comparison")
        checks = "".join(
            _comparison_row(check) for check in result["checks"] if isinstance(check, dict)
        )
        plots = []
        for name in target.artifacts:
            if name.endswith(".png"):
                data = base64.b64encode((directory / name).read_bytes()).decode()
                plots.append(
                    f'<figure><img src="data:image/png;base64,{data}" '
                    f'alt="{escape(target.label)}"></figure>'
                )
        links = " · ".join(
            f'<a href="{escape(name)}">{escape(name)}</a>' for name in target.artifacts
        )
        sections.append(
            f"<section><h2>{escape(target.label)}</h2>"
            f"<p><strong>{escape(str(result['status']).capitalize())}</strong> · "
            f"{escape(target.method)}</p><p>{escape(target.comparison)} "
            f'<a href="{escape(target.reference)}">Source (article p. {target.page})</a></p>'
            '<div class="scroll"><table><thead><tr><th>Check</th><th>Published</th>'
            f"<th>Recomputed</th><th>Tolerance</th></tr></thead><tbody>{checks}</tbody></table></div>"
            f"{''.join(plots)}<p>{links}</p></section>"
        )
    sources = "".join(
        f'<li><a href="{escape(asset.url)}">{escape(asset.title)}</a> · {escape(asset.use)} '
        f"<code>{asset.sha256}</code></li>" for asset in paper.sources
    )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(paper.citation)}</title><style>{_STYLE}</style>"
        f"<h1>{escape(paper.citation)}</h1>"
        f'<p><a href="{escape(paper.article)}">Version {paper.version} · {escape(paper.doi)}</a>'
        f' · <a href="{escape(paper.pdf)}">Publisher PDF</a> · {paper.accession}</p>'
        f"<p><strong>{summary['matched_targets']}/{summary['paper_targets']}</strong> "
        "registered targets match their published checks. All plots were generated from "
        "the deposited gene counts. Comparisons use exact counts and published rounding, "
        "with ranges for values read from static plots. Fonts, rendering and axis reflection "
        "are allowed to differ.</p>"
        "<p>Figure 3 uses the PDF’s edgeR 3.14.0 prior count of 0.25. "
        "The separately linked author MDS coordinates match a prior count of 2. "
        "Each target uses its own published coordinates and exposes its own computed metrics.</p>"
        "<p>Figure 6 uses the historical annotation databases and the PDF’s log-CPM scale. "
        "The linked author plot instead stores raw counts and has annotation label updates. "
        "The offline explorer offers both sample scales. "
        f"Online label differences by Entrez ID: {summary['online_symbol_differences']} symbols "
        f"and {summary['online_chromosome_differences']} chromosome labels.</p>"
        "<p>Figure 8 uses the current limma axis from negative to positive t "
        "(Down to Up). The printed plot runs in the opposite direction. "
        "The t statistics, gene-set memberships and enrichment directions are compared "
        "independently of left-to-right layout.</p>"
        f"<p>Runtime R {escape(str(summary.get('R')))} · "
        f"{escape(json.dumps(summary.get('software'), ensure_ascii=False))}</p>"
        f"<details><summary>Source assets and checksums</summary><ul>{sources}</ul></details>"
        f"{''.join(sections)}</html>"
    )


def _comparison_row(check: dict[str, JsonValue]) -> str:
    expected = check["range"] if check["range"] is not None else check["expected"]
    data = (check["metric"], expected, check["observed"], check["tolerance"])
    cells = "".join(f"<td>{escape(str(value))}</td>" for value in data)
    return f"<tr>{cells}</tr>"
