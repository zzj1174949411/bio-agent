"""The shared plan boundary remains deterministic and preserves comparison semantics."""

import pytest

from bioagent.domain.plans import AnalysisPlan

DATASET = "b8b439c9-c576-4f87-ae41-69e0810c38c9"
OTHER = "224ef919-2d49-4d5c-a67d-893969df15ef"


@pytest.mark.parametrize(
    ("dataset", "factor", "levels", "message"),
    [
        (OTHER, "condition", ("AD", "Control"), "dataset_id does not match"),
        (DATASET, "unknown", ("AD", "Control"), "factor is not present"),
        (DATASET, "condition", ("AD", "Control", "Other"), "exactly two observed levels"),
        (DATASET, "condition", ("AD", "Other"), "levels do not match observed levels"),
    ],
)
def test_shared_validation_rejects_incompatible_metadata(dataset, factor, levels, message):
    from bioagent.domain.planning import PlanningDatasetSummary, validate_plan_summary

    summary = PlanningDatasetSummary(
        dataset_id=DATASET, feature_count=100, sample_count=6,
        categorical_levels={"condition": levels},
    )
    plan = AnalysisPlan(dataset_id=dataset, comparison={
        "factor": factor, "numerator": "AD", "denominator": "Control",
    })
    with pytest.raises(ValueError, match=message):
        validate_plan_summary(plan, summary)


def test_shared_validation_preserves_direction_and_immutable_summary():
    from bioagent.domain.planning import PlanningDatasetSummary, validate_plan_summary

    summary = PlanningDatasetSummary(
        dataset_id=DATASET, feature_count=100, sample_count=6,
        categorical_levels={"condition": ("AD", "Control")},
    )
    plan = AnalysisPlan(dataset_id=DATASET, comparison={
        "factor": "condition", "numerator": "Control", "denominator": "AD",
    })
    assert validate_plan_summary(plan, summary) is None
    assert plan.comparison.numerator == "Control" and plan.comparison.denominator == "AD"
    with pytest.raises(TypeError):
        summary.categorical_levels["condition"] = ("Other", "Control")
    assert summary.model_dump(mode="json")["categorical_levels"] == {
        "condition": ["AD", "Control"],
    }
