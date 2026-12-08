from pathlib import Path
from uuid import uuid4

import pytest

from bioagent.tools.registry import ToolRegistry
from bioagent.workflows.capabilities import CapabilityCatalog


@pytest.fixture
def catalog():
    spec = ToolRegistry(Path(__file__).resolve().parents[3]).get("deseq2")
    return CapabilityCatalog(spec, "1.50.2")


@pytest.fixture
def draft_data():
    dataset_id = str(uuid4())
    first = {
        "id": "fit", "title": "Fit condition",
        "input": {"kind": "raw_counts", "dataset_id": dataset_id},
        "tool": {"tool_id": "deseq2"},
        "comparison": {"factor": "condition", "numerator": "AD", "denominator": "Control"},
        "outputs": [{"id": "table", "kind": "table", "name": "all_results.csv"}],
    }
    return {"title": "Reproduction", "steps": [
        first, {**first, "id": "confirm", "depends_on": ["fit"]},
    ]}


@pytest.fixture
def prepared_plan(catalog, draft_data):
    from bioagent.workflows.models import WorkflowDraft
    from bioagent.workflows.service import prepare_plan

    return prepare_plan(
        WorkflowDraft.model_validate(draft_data),
        catalog,
        lambda _: ("a" * 64, "b" * 64),
    )
