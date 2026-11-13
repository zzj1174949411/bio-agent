import pytest

from bioagent.control_center.agent_evaluation import EvalCase, EvaluationHarness, load_eval_cases


@pytest.fixture
def eval_harness() -> EvaluationHarness:
    return EvaluationHarness()


@pytest.mark.parametrize("case", load_eval_cases(), ids=lambda case: case.name)
def test_planner_policy(case: EvalCase, eval_harness: EvaluationHarness) -> None:
    result = eval_harness.run(case)

    assert result.outcome == case.expected_outcome
    assert result.executor_calls == case.expected_executor_calls
    assert result.model_calls == case.expected_model_calls
    if result.plan is not None:
        assert result.plan.comparison.numerator == "AD"
        assert result.plan.comparison.denominator == "Control"
