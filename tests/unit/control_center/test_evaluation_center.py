import copy
import json
from pathlib import Path

import pytest

from bioagent.control_center.evaluations import EvaluationError, EvaluationStore
from bioagent.knowledge.evaluation import run_evaluation


def fixture():
    dataset = json.loads(
        (Path(__file__).parents[3] / "evals/literature/example.json").read_text(encoding="utf-8")
    )
    report = run_evaluation(dataset, split="all")
    return dataset, report


def test_full_denominator_and_unknown_scores_survive_restart(tmp_path):
    dataset, report = fixture()
    with EvaluationStore(tmp_path / "eval.sqlite") as store:
        run = store.import_rag(dataset, report)
        assert run["total"] == 2 and run["scored"] == 0 and run["mean_all"] is None
        identity = run["id"]
    with EvaluationStore(tmp_path / "eval.sqlite") as store:
        detail = store.get(identity)
        assert len(detail["rows"]) == 2
        assert detail["execution"] == "dry-run" and detail["verification"] == "IMPORTED_UNVERIFIED"
        with pytest.raises(EvaluationError, match="UNRUN_CANNOT_BE_SCORED"):
            store.score(identity, "demo_table", {"correct": 1}, 1)


def test_import_cannot_hide_failed_or_missing_questions(tmp_path):
    dataset, report = fixture()
    with EvaluationStore(tmp_path / "e.sqlite") as store:
        for change in ("missing", "duplicate", "hash"):
            bad = copy.deepcopy(report)
            if change == "missing":
                bad["results"].pop()
            elif change == "duplicate":
                bad["results"][1]["question_id"] = bad["results"][0]["question_id"]
            else:
                bad["protocol_sha256"] = "0" * 64
            with pytest.raises(EvaluationError):
                store.import_rag(dataset, bad)


def test_human_scoring_is_revisioned_and_never_coerces_missing_to_zero(tmp_path):
    dataset, report = fixture()
    report["execution"] = "live"
    report["results"][0].update(status="COMPLETED", answer="synthetic")
    report["results"][1].update(status="FAILED", reason="MODEL_TIMEOUT")
    with EvaluationStore(tmp_path / "e.sqlite") as store:
        run = store.import_rag(dataset, report)
        result = store.score(run["id"], "demo_table", {"correct": 1}, 1)
        assert result["scored"] == 1 and result["mean_scored"] == 1
        assert result["mean_all"] is None and result["total"] == 2
        with pytest.raises(EvaluationError, match="EVALUATION_REVISION_CONFLICT"):
            store.score(run["id"], "demo_table", {"correct": 0}, 1)
        with pytest.raises(EvaluationError, match="FAILED_CANNOT_BE_CORRECT"):
            store.score(run["id"], "demo_absent", {"correct": 1}, 2)
        with pytest.raises(EvaluationError):
            store.score(run["id"], "demo_table", {"correct": float("nan")}, 2)


def test_strict_pairs_require_same_frozen_protocol(tmp_path):
    dataset, report = fixture()
    with EvaluationStore(tmp_path / "e.sqlite") as store:
        left = store.import_rag(dataset, report)
        right = store.import_rag(dataset, report)
        comparison = store.compare(left["id"], right["id"])
        assert comparison["mean_difference"] is None and comparison["scored_pairs"] == 0
        changed = copy.deepcopy(report)
        changed["model_snapshot"] = {
            "model": "other",
            "provider": "ollama",
            "base_url": "http://localhost:11434",
            "revision": 1,
            "structured_method": "function_calling",
            "thinking": "default",
        }
        other = store.import_rag(dataset, changed)
        with pytest.raises(EvaluationError, match="EVALUATION_PROTOCOL_MISMATCH"):
            store.compare(left["id"], other["id"])


def test_agent_import_validates_full_protocol_and_discards_private_extras(tmp_path):
    from bioagent.control_center.evaluations import AgentDataset, _hash

    dataset = AgentDataset.model_validate(
        {
            "dataset_id": "agent-demo",
            "kind": "synthetic_example",
            "questions": [
                {
                    "id": "q",
                    "question": "propose plan",
                    "category": "planner",
                    "rubric": "approval required",
                }
            ],
        }
    ).model_dump(mode="json")
    report = {
        "schema_version": "agent-results.v1",
        "protocol_sha256": _hash(dataset),
        "execution": "mock",
        "split": "development",
        "results": [
            {
                "question_id": "q",
                "status": "COMPLETED",
                "answer": "plan",
                "diagnostic": "private-key",
            }
        ],
        "api_key": "private-key",
    }
    with EvaluationStore(tmp_path / "e.sqlite") as store:
        result = store.import_agent(dataset, report)
        assert result["total"] == 1 and "private-key" not in str(result)
        assert result["mean_all"] is None
        legacy = copy.deepcopy(dataset)
        legacy["questions"][0].pop("expected_action")
        legacy["questions"][0].pop("dataset_ids")
        old_report = {**report, "protocol_sha256": _hash(legacy)}
        assert store.import_agent(legacy, old_report)["total"] == 1
        report["results"].append(report["results"][0])
        with pytest.raises(EvaluationError):
            store.import_agent(dataset, report)


def test_rag_no_evidence_is_a_valid_abstention_result(tmp_path):
    dataset, report = fixture()
    report["execution"] = "live"
    report["results"][1].update(status="NO_EVIDENCE", reason="NO_EVIDENCE")
    with EvaluationStore(tmp_path / "e.sqlite") as store:
        run = store.import_rag(dataset, report)
        assert run["counts"] == {"NOT_RUN": 1, "NO_EVIDENCE": 1}
        scored = store.score(run["id"], "demo_absent", {"correct_abstention": 1}, 1)
        assert scored["mean_all"] is None and scored["scored"] == 0
