"""Evidence-bound facts. Values are checked and rendered from registered artifacts."""

import csv
import json
from decimal import Decimal, DecimalException, InvalidOperation, localcontext
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from bioagent.services.research import ResearchRun, ResearchService
from bioagent.services.research_papers import read_paper
from bioagent.workbench.harness.contracts import Frozen

BULK_RESULT_FIELDS = ("tested_genes", "significant", "significant_up", "significant_down")
BULK_SUMMARY_FIELDS = ("samples", "input_genes", *BULK_RESULT_FIELDS)


class FactReference(Frozen):
    chat_id: UUID
    run_id: UUID
    artifact: Literal["differential.csv", "analysis_summary.json", "figure-comparisons.json"]
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    field: Literal[
        "logFC",
        "AveExpr",
        "PValue",
        "FDR",
        "samples",
        "input_genes",
        "retained_genes",
        "tested_genes",
        "significant",
        "significant_up",
        "significant_down",
        "matched_targets",
        "paper_targets",
    ]
    row_key: str | None = Field(default=None, max_length=128)
    value: str = Field(max_length=96)
    unit: Literal["log2", "log2_CPM", "probability", "count"]
    comparison: str | None = Field(default=None, max_length=128)
    numerator: str | None = Field(default=None, max_length=128)
    denominator: str | None = Field(default=None, max_length=128)
    direction: Literal["higher", "lower", "equal"] | None = None


class CheckResult(Frozen):
    ok: bool
    errors: tuple[str, ...] = ()
    checked: tuple[str, ...] = ()


def check_numeric_fact(claim: FactReference, *, authoritative: dict[str, Any]) -> CheckResult:
    errors: list[str] = []
    try:
        observed, expected = Decimal(claim.value), Decimal(str(authoritative["value"]))
        if (
            not observed.is_finite()
            or not expected.is_finite()
            or (abs(observed.adjusted()) > 1000 or abs(expected.adjusted()) > 1000)
        ):
            raise InvalidOperation
        # Registered display contract: at least four significant digits, never
        # the paper's graphical absolute tolerance. Canonical values are retained.
        with localcontext() as ctx:
            ctx.prec = 50
            tolerance = (
                Decimal(0)
                if claim.unit == "count"
                else (Decimal(5).scaleb(expected.adjusted() - 4) if expected else Decimal(0))
            )
            if abs(observed - expected) > tolerance:
                errors.append("NUMERIC_VALUE_MISMATCH")
    except (DecimalException, ValueError):
        errors.append("NUMERIC_NONFINITE")
        expected = Decimal(0)
    for field, code in [
        ("unit", "UNIT_MISMATCH"),
        ("comparison", "COMPARISON_MISMATCH"),
        ("numerator", "COMPARISON_MISMATCH"),
        ("denominator", "COMPARISON_MISMATCH"),
    ]:
        if getattr(claim, field) != authoritative.get(field):
            errors.append(code)
    if claim.field == "logFC":
        direction = "higher" if expected > 0 else "lower" if expected < 0 else "equal"
        if not claim.numerator or not claim.denominator or claim.direction != direction:
            errors.append("COMPARISON_DIRECTION_MISMATCH")
    elif claim.direction is not None:
        errors.append("DIRECTION_NOT_APPLICABLE")
    return CheckResult(
        ok=not errors,
        errors=tuple(dict.fromkeys(errors)),
        checked=("number", "unit", "comparison", "direction"),
    )


class EvidenceResolver:
    def __init__(self, research: ResearchService, chat_id: UUID):
        self.research, self.chat_id = research, chat_id
        # Lifetime is one review/catalog/publication operation, never a global cache.
        self._runs: dict[UUID, ResearchRun] = {}
        self._blobs: dict[tuple[UUID, str], bytes] = {}

    def resolve(self, fact: FactReference) -> dict[str, Any]:
        if fact.chat_id != self.chat_id:
            raise ValueError("EVIDENCE_OWNERSHIP_MISMATCH")
        if fact.run_id not in self._runs:
            self._runs[fact.run_id] = self.research.verify_evidence(self.chat_id, fact.run_id)
        run = self._runs[fact.run_id]
        revisions: dict[str, str] = {}

        def artifact(name: str) -> bytes:
            key = (fact.run_id, name)
            if key not in self._blobs:
                path = self.research.artifact(self.chat_id, fact.run_id, name)
                self._blobs[key] = path.read_bytes()
            data = self._blobs[key]
            record = next(item for item in run.artifacts if item.name == name)
            actual = sha256(data).hexdigest()
            if actual != record.sha256:
                raise ValueError("EVIDENCE_HASH_CHANGED")
            revisions[name] = actual
            return data

        raw = artifact(fact.artifact)
        if revisions[fact.artifact] != fact.artifact_sha256:
            raise ValueError("EVIDENCE_HASH_CHANGED")
        result: dict[str, Any] = dict(
            unit="count", comparison=None, numerator=None, denominator=None
        )
        if fact.artifact == "differential.csv":
            if fact.field not in {"logFC", "AveExpr", "PValue", "FDR"} or not fact.row_key:
                raise ValueError("EVIDENCE_FIELD_INVALID")
            rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
            matched = [
                r
                for r in rows
                if r.get("feature_id") == fact.row_key
                and r.get("contrast", fact.comparison) == fact.comparison
            ]
            if len(matched) != 1:
                raise ValueError("EVIDENCE_ROW_INVALID")
            if run.plan.kind == "paper":
                contrasts = list(csv.DictReader(artifact("contrasts.csv").decode().splitlines()))
                weights = {r["term"]: Decimal(r[str(fact.comparison)]) for r in contrasts}
                plus = [k for k, v in weights.items() if v == 1]
                minus = [k for k, v in weights.items() if v == -1]
                if (
                    len(plus) != 1
                    or len(minus) != 1
                    or any(v not in {Decimal(-1), Decimal(0), Decimal(1)} for v in weights.values())
                ):
                    raise ValueError("COMPARISON_DEFINITION_INVALID")
                numerator, denominator = plus[0], minus[0]
            else:
                plan = run.plan.model_dump()
                numerator, denominator = plan.get("numerator"), plan.get("denominator")
                if (
                    not numerator
                    or not denominator
                    or fact.comparison != (str(numerator) + "vs" + str(denominator))
                ):
                    raise ValueError("COMPARISON_DEFINITION_INVALID")
            result.update(
                value=matched[0][fact.field],
                comparison=fact.comparison,
                numerator=numerator,
                denominator=denominator,
                unit={
                    "logFC": "log2",
                    "AveExpr": "log2_CPM",
                    "PValue": "probability",
                    "FDR": "probability",
                }[fact.field],
            )
        elif fact.field in {"matched_targets", "paper_targets"}:
            if run.plan.kind != "paper" or fact.row_key is not None:
                raise ValueError("EVIDENCE_FIELD_INVALID")
            figures = json.loads(artifact("figure-comparisons.json"))
            summary = json.loads(artifact("analysis_summary.json"))
            paper = read_paper(run.plan.paper_id)
            targets = figures["targets"]
            if (
                figures["version"] != paper.version
                or figures["doi"] != paper.doi
                or (
                    len(targets) != len(paper.targets)
                    or {t["id"] for t in targets} != {t.id for t in paper.targets}
                )
            ):
                raise ValueError("PAPER_TARGETS_MISMATCH")
            if targets != summary["figure_comparisons"]:
                raise ValueError("PAPER_SUMMARY_MISMATCH")
            for target in targets:
                if not target["checks"] or target["status"] != (
                    "matched"
                    if all(c["matches"] is True for c in target["checks"])
                    else "different"
                ):
                    raise ValueError("PAPER_TARGETS_MISMATCH")
            count = sum(t["status"] == "matched" for t in targets)
            if summary["matched_targets"] != count or summary["paper_targets"] != len(targets):
                raise ValueError("PAPER_SUMMARY_MISMATCH")
            result["value"] = str(count if fact.field == "matched_targets" else len(targets))
        elif (
            fact.artifact == "analysis_summary.json"
            and fact.field in {"samples", "input_genes", "retained_genes", *BULK_RESULT_FIELDS}
            and fact.row_key is None
        ):
            if fact.field in BULK_RESULT_FIELDS and run.plan.kind not in {"edger", "limma-voom"}:
                raise ValueError("EVIDENCE_FIELD_INVALID")
            value = json.loads(raw)[fact.field]
            if fact.field in BULK_RESULT_FIELDS and (type(value) is not int or value < 0):
                raise ValueError("EVIDENCE_COUNT_INVALID")
            result["value"] = str(value)
        else:
            raise ValueError("EVIDENCE_FIELD_INVALID")
        try:
            number = Decimal(result["value"])
            if not number.is_finite() or abs(number.adjusted()) > 1000:
                raise InvalidOperation
        except DecimalException as error:
            raise ValueError("NUMERIC_NONFINITE") from error
        result["revision"] = sha256(
            json.dumps(
                {
                    "run": run.model_dump(mode="json", exclude={"progress"}),
                    "artifacts": revisions,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        result["reference"] = fact.model_dump(mode="json")
        result["method"] = "TREAT BH" if run.plan.kind == "paper" else run.plan.kind
        return result
