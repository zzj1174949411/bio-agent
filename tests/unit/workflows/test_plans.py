from uuid import uuid4

import pytest
from pydantic import ValidationError

from bioagent.workflows.models import WorkflowDraft


def step(name: str, *, depends_on=(), inputs=None, outputs=None):
    return {
        "id": name,
        "title": name,
        "tool": {"tool_id": "deseq2"},
        "depends_on": depends_on,
        "input": inputs or {"kind": "raw_counts", "dataset_id": str(uuid4())},
        "comparison": {"factor": "condition", "numerator": "AD", "denominator": "Control"},
        "outputs": outputs or [{"id": "table", "kind": "table", "name": "all_results.csv"}],
    }


@pytest.mark.parametrize("steps", [
    [step("a"), step("a")],
    [step("a", depends_on=["b"]), step("b", depends_on=["a"])],
    [step("a", depends_on=["missing"])],
    [step("a"), step("b", depends_on=["a"], inputs={
        "kind": "table", "step_id": "a", "output_id": "missing",
    })],
    [step("a"), step("b", depends_on=["a"], inputs={
        "kind": "figure", "step_id": "a", "output_id": "table",
    })],
    [step("a", outputs=[{"id": "chart", "kind": "figure", "name": "../data.png"}])],
])
def test_rejects_invalid_graphs(steps):
    with pytest.raises(ValidationError):
        WorkflowDraft(title="Paper figures", steps=steps)


def test_dependencies_are_resolved_regardless_of_input_order():
    draft = WorkflowDraft(title="Paper figures", steps=[
        step("b", depends_on=["a"]), step("a"),
    ])
    assert draft.topological_order() == ("a", "b")
