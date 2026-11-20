from datetime import UTC, datetime
from uuid import uuid4

import pytest

from bioagent.workflows.models import WorkflowConflict, WorkflowRun
from bioagent.workflows.store import WorkflowStore


def test_store_rejects_lost_update_and_preserves_history(tmp_path, prepared_plan):
    path = tmp_path / "workflow.sqlite"
    stamp = datetime.now(UTC)
    initial = WorkflowRun.new(uuid4(), prepared_plan, stamp)
    store = WorkflowStore(path)
    store.create(initial)
    replacement = initial.model_copy(update={"title": "revised", "state_version": 2})
    store.save(replacement, expected_state_version=1, event="AMENDED")
    with pytest.raises(WorkflowConflict, match="WORKFLOW_STATE_CONFLICT"):
        store.save(replacement, expected_state_version=1, event="DUPLICATE")
    updated = WorkflowStore(path).read(initial.id)
    assert updated.title == "revised"
    assert [event.kind for event in store.events(initial.id)] == ["CREATED", "AMENDED"]
