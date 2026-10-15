import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError


def example():
    return json.loads(Path("evals/literature/example.json").read_text(encoding="utf-8"))


def test_contract_rejects_duplicate_split_and_stale_evidence():
    from bioagent.knowledge.evaluation import EvaluationDataset

    data = example()
    valid = EvaluationDataset.model_validate(data)
    assert "reference_claims" not in json.dumps(valid.generation_questions())
    duplicate = copy.deepcopy(data)
    duplicate["questions"].append({**duplicate["questions"][0], "split": "heldout"})
    with pytest.raises(ValidationError):
        EvaluationDataset.model_validate(duplicate)
    stale = copy.deepcopy(data)
    stale["questions"][0]["reference_evidence"][0]["parse_revision"] = (
        "00000000-0000-0000-0000-000000000099"
    )
    with pytest.raises(ValidationError):
        EvaluationDataset.model_validate(stale)


def test_live_requires_positive_budgets_and_rejects_other_modes():
    from bioagent.knowledge.evaluation import LiveBudget, run_evaluation

    with pytest.raises(ValidationError):
        LiveBudget(max_calls=0, max_input_tokens=100, max_output_tokens=100)
    with pytest.raises(ValueError, match="LIVE_BUDGET_REQUIRED"):
        run_evaluation(example(), live=True)
    with pytest.raises(ValueError, match="MODE_NOT_IMPLEMENTED"):
        run_evaluation(example(), mode="hybrid")


def test_dry_run_never_touches_api_and_wiki_input_has_no_questions():
    import httpx

    from bioagent.knowledge.evaluation import EvaluationDataset, run_evaluation

    def forbidden(_):
        pytest.fail("dry-run accessed API")

    with httpx.Client(transport=httpx.MockTransport(forbidden)) as client:
        report = run_evaluation(example(), client=client, split="all")
    assert report["counts"] == {"NOT_RUN": 2}
    assert report["quality_status"] == "REAL_BASELINE_PENDING"
    assert report["implementation_sha256"]
    assert "question" not in json.dumps(
        EvaluationDataset.model_validate(example()).wiki_build_input()
    )


@pytest.mark.parametrize("failure", ["terminal", "transport", "api_rejected", "interrupted"])
def test_mock_api_success_failure_budget_stop_and_no_reference_leak(failure, tmp_path):
    from uuid import uuid4

    import httpx

    from bioagent.knowledge.evaluation import LiveBudget, run_evaluation
    from bioagent.models.profiles import ModelSnapshot

    data = example()
    # Two real attempts and one unrun, sharing the same locked protocol.
    second = {**copy.deepcopy(data["questions"][0]), "id": "second", "question": "第二个合成问题"}
    data["questions"].insert(1, second)
    profile_id = uuid4()
    snapshot = ModelSnapshot(
        provider="openai_compatible",
        model="gpt-4o-2024-08-06",
        base_url="https://api.openai.com/v1",
        revision=1,
        thinking="default",
        structured_method="function_calling",
    ).model_dump(mode="json")
    posts = []

    def api(request):
        if request.url.path.endswith("bootstrap"):
            return httpx.Response(200, json={"csrf_token": "synthetic-token"})
        if request.url.path.endswith("model-profiles"):
            return httpx.Response(
                200, json={"items": [{"id": str(profile_id), **snapshot}], "next_cursor": None}
            )
        assert request.url.path == "/api/v1/knowledge/ask"
        assert request.headers["X-CSRF-Token"] == "synthetic-token"
        body = json.loads(request.content)
        assert "reference_claims" not in str(body) and "reference_evidence" not in str(body)
        assert "12.5" not in str(body)
        posts.append(body)
        if len(posts) == 2 and failure == "transport":
            raise httpx.ReadTimeout("synthetic-private-body C:/secret")
        if len(posts) == 2 and failure == "interrupted":
            raise KeyboardInterrupt()
        if len(posts) == 2 and failure == "api_rejected":
            return httpx.Response(
                422,
                json={
                    "detail": {
                        "code": "EVALUATION_LIMITS_UNSUPPORTED",
                        "private": "synthetic-private-body",
                    }
                },
            )
        task = dict(
            id=str(uuid4()),
            status="COMPLETED" if len(posts) == 1 else "FAILED",
            model_profile_id=str(profile_id),
            snapshot=snapshot,
            created_at="fixture",
            updated_at="fixture",
            status_url="/ignored",
            events_url="/ignored",
            evaluation=body["evaluation"],
            answer="Synthetic answer" if len(posts) == 1 else None,
            error_code=None if len(posts) == 1 else "MODEL_TIMEOUT",
            usage=None,
        )
        return httpx.Response(202, json=task)

    with httpx.Client(
        base_url="http://localhost:8000", transport=httpx.MockTransport(api)
    ) as client:

        def run():
            return run_evaluation(
                data,
                live=True,
                client=client,
                model_profile_id=profile_id,
                split="all",
                budget=LiveBudget(max_calls=2, max_input_tokens=64000, max_output_tokens=4000),
                checkpoint=tmp_path / "results.json",
            )

        if failure == "interrupted":
            with pytest.raises(KeyboardInterrupt):
                run()
            report = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
        else:
            report = run()
    assert len(posts) == 2
    assert report["counts"] == {"COMPLETED": 1, "FAILED": 1, "NOT_RUN": 1}
    assert report["reserved"] == {"calls": 2, "input_tokens": 64000, "output_tokens": 4000}
    assert report.get("actual_usage_complete", False) is False
    assert "private-body" not in json.dumps(report)
    if failure == "api_rejected":
        assert report["results"][1]["reason"] == "EVALUATION_LIMITS_UNSUPPORTED"
    # A stop must still write all rows, including the unrun denominator.
    assert len(json.loads((tmp_path / "results.json").read_text())["results"]) == 3


def test_blind_blank_scores_and_pairs_cannot_be_reported_as_zero(tmp_path):
    from bioagent.knowledge.evaluation import (
        EvaluationDataset,
        export_blind,
        paired_summary,
        read_scores,
        run_evaluation,
        summarize,
    )

    data = EvaluationDataset.model_validate(example())
    report = run_evaluation(example(), split="all")
    with pytest.raises(ValueError, match="LIVE"):
        export_blind(data, [report], tmp_path)
    # Synthetic wrapper tests export/scoring mechanics, never a real quality result.
    report["execution"] = "live"
    report["results"][0].update(status="COMPLETED", answer="Synthetic")
    export_blind(data, [report], tmp_path)
    packet = (tmp_path / "blind-packet.json").read_text(encoding="utf-8")
    assert "rag" not in packet and "reference_claims" not in packet
    scores = read_scores(
        tmp_path / "scores.csv",
        json.loads((tmp_path / "manager-key.json").read_text(encoding="utf-8")),
        report["run_id"],
    )
    result = summarize(report, scores)
    assert result["total"] == 2 and result["quality_status"] == "HUMAN_REVIEW_PENDING"
    assert result["categories"]["table_numeric"]["correct"]["mean_scored"] is None
    pair = paired_summary(report, report, scores, scores)
    assert pair["scored_pairs"] == 0 and pair["mean_difference_scored"] is None
    changed = {**report, "generation": {"context_max_bytes": 1}}
    with pytest.raises(ValueError, match="PROTOCOL"):
        paired_summary(report, changed, scores, scores)
    filled = {row["question_id"]: {"correct": 1.0} for row in report["results"]}
    with pytest.raises(ValueError, match="UNRUN"):
        summarize(report, filled)
    assert (tmp_path / "reference-sheet.json").exists()
    truncated = {**report, "results": report["results"][:1]}
    with pytest.raises(ValueError, match="QUESTION_SET"):
        export_blind(data, [truncated], tmp_path / "partial")
