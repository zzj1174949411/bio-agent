"""Real registered-service evidence reads for a minimal published bulk fixture."""

import asyncio
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from bioagent.services.research import (
    FILES,
    BulkPlan,
    ProteomicsPlan,
    ResearchArtifact,
    ResearchRun,
    ResearchService,
    _digest,
)
from bioagent.workbench.harness.claims import EvidenceResolver, FactReference, check_numeric_fact
from bioagent.workbench.harness.contracts import AssistantStep
from bioagent.workbench.harness.finalize import Finalizer, evidence_catalog
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.store import WorkbenchStore

ROOT = Path(__file__).resolve().parents[3]
SUMMARY = dict(samples=4, input_genes=5, tested_genes=3,
               significant=2, significant_up=1, significant_down=1)


def install_bulk(service, chat, kind="edger", **summary_changes):
    """Install tiny immutable files; never mock the resolver or execute statistics."""
    plan_type = ProteomicsPlan if kind == "proteomics" else BulkPlan
    plan = plan_type(kind=kind, factor="condition", numerator="Tumor", denominator="Normal")
    identity = uuid4()
    directory = service._directory(chat, identity)
    directory.mkdir(parents=True)
    input_key = "abundance" if kind == "proteomics" else "counts"
    inputs = {
        input_key: b"feature_id,s1,s2,s3,s4\ng1,5,6,2,1\ng2,1,1,4,4\n"
                   b"g3,0,0,0,0\ng4,2,2,1,1\ng5,0,1,0,0\n",
        "metadata": b"sample_id,condition\ns1,Tumor\ns2,Tumor\ns3,Normal\ns4,Normal\n",
    }
    hashes = {}
    for name, raw in inputs.items():
        (directory / FILES[name]).write_bytes(raw)
        hashes[name] = sha256(raw).hexdigest()
    script = service._fingerprint(plan)
    run = ResearchRun(id=identity, chat=chat, plan=plan, input_hashes=hashes,
        script_sha256=script, digest=_digest(plan, hashes, script), status="COMPLETED",
        created_at=datetime.now(UTC), approved_at=datetime.now(UTC))
    summary = SUMMARY | summary_changes
    blobs = {
        "analysis_summary.json": json.dumps(summary).encode(),
        "manifest.json": json.dumps(dict(run_id=str(identity), approval_digest=run.digest,
            inputs=hashes, script_sha256=script,
            script_files=service._script_files(plan))).encode(),
    }
    artifacts = []
    for name, raw in blobs.items():
        (directory / name).write_bytes(raw)
        artifacts.append(ResearchArtifact(name=name, sha256=sha256(raw).hexdigest(), size=len(raw)))
    run = run.model_copy(update={"summary": summary, "artifacts": tuple(artifacts)})
    service._write(run)
    return SimpleNamespace(service=service, run=run, directory=directory)


@pytest.fixture
def service(tmp_path):
    return ResearchService(tmp_path / "research", ROOT, "Rscript", SimpleNamespace())


def reference(item, field="significant", **updates):
    return FactReference.model_validate(dict(chat_id=item.run.chat, run_id=item.run.id,
        artifact="analysis_summary.json", artifact_sha256=next(
            a.sha256 for a in item.run.artifacts if a.name == "analysis_summary.json"),
        field=field, value=str(item.run.summary[field]), unit="count") | updates)


@pytest.mark.parametrize("kind", ["edger", "limma-voom"])
def test_catalog_exposes_bulk_summary_fields_without_paper_retained_genes(service, kind):
    item = install_bulk(service, uuid4(), kind)
    catalog = evidence_catalog(service, item.run.chat)
    assert catalog["errors"] == []
    assert {fact["field"]: fact["value"] for fact in catalog["facts"]} == {
        key: str(value) for key, value in SUMMARY.items()}
    assert all(f["artifact"] == "analysis_summary.json" for f in catalog["facts"])


@pytest.mark.parametrize("kind", ["edger", "limma-voom"])
def test_bulk_integer_facts_resolve_canonical_values_and_compare_exactly(service, kind):
    item = install_bulk(service, uuid4(), kind)
    resolver = EvidenceResolver(service, item.run.chat)
    for field in ("tested_genes", "significant", "significant_up", "significant_down"):
        ref = reference(item, field)
        authority = resolver.resolve(ref)
        assert authority["value"] == str(SUMMARY[field])
        assert authority["method"] == kind
        assert check_numeric_fact(ref, authoritative=authority).ok
        assert not check_numeric_fact(ref.model_copy(update={"value": str(SUMMARY[field] + 0.1)}),
                                      authoritative=authority).ok


@pytest.mark.parametrize("damage", ["owner", "hash", "artifact", "input", "status", "manifest"])
def test_bulk_counts_keep_ownership_completion_input_and_artifact_checks(service, damage):
    item = install_bulk(service, uuid4())
    ref = reference(item)
    if damage == "owner":
        ref = ref.model_copy(update={"chat_id": uuid4()})
    elif damage == "hash":
        ref = ref.model_copy(update={"artifact_sha256": "f" * 64})
    elif damage == "status":
        service._write(item.run.model_copy(update={"status": "AWAITING_APPROVAL"}))
    else:
        name = {"artifact": "analysis_summary.json", "input": FILES["counts"],
                "manifest": "manifest.json"}[damage]
        (item.directory / name).write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        EvidenceResolver(service, item.run.chat).resolve(ref)


@pytest.mark.parametrize("value", [True, -1, 1.5, "2"])
def test_registered_count_fields_require_nonnegative_json_integers(service, value):
    item = install_bulk(service, uuid4(), significant=value)
    with pytest.raises(ValueError, match="EVIDENCE_COUNT_INVALID"):
        EvidenceResolver(service, item.run.chat).resolve(reference(item))


def test_bulk_count_names_are_not_an_allowlist_for_other_methods(service):
    item = install_bulk(service, uuid4(), "proteomics")
    with pytest.raises(ValueError, match="EVIDENCE_FIELD_INVALID"):
        EvidenceResolver(service, item.run.chat).resolve(reference(item))


def test_bulk_result_count_answer_can_be_published_from_real_artifact_evidence(service, tmp_path):
    with WorkbenchStore(tmp_path / "workbench.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        item = install_bulk(service, chat.id)
        turn = store.begin_turn(chat.id, uuid4(), "结果有多少显著基因？", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step_id = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(step_id=step_id, content=json.dumps(dict(
            facts=[reference(item).model_dump(mode="json")], interpretation="", limitations=[])))
        store.harness.settle_step(step_id, step)
        assert asyncio.run(Finalizer(store, service).finish(turn.id, step, None))
        answer = next(m.content for m in store.list_messages(chat.id).items
                      if m.role == "assistant")
        assert "significant = 2 count" in answer
        assert "rejected" not in answer and "TARGET_RUN_REQUIRED" not in answer
