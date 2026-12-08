import json

import pytest

from bioagent.workbench.harness.contracts import ProtocolMessage, ToolCall
from bioagent.workbench.harness.protocol import StepAccumulator, validate_history


def test_same_arguments_keep_both_call_ids():
    messages = (
        ProtocolMessage(role="assistant", content="", tool_calls=(
            ToolCall(id="a", name="lookup", arguments_json='{"id":"x"}'),
            ToolCall(id="b", name="lookup", arguments_json='{"id":"x"}'),
        )),
        ProtocolMessage(role="tool", content='{"ok":true}', tool_call_id="a"),
        ProtocolMessage(role="tool", content='{"ok":true}', tool_call_id="b"),
    )
    validate_history(messages)
    assert tuple(call.id for call in messages[0].tool_calls) == ("a", "b")


@pytest.mark.parametrize("history,code", [
    ((ProtocolMessage(role="tool", content="x", tool_call_id="missing"),),
     "TOOL_RESULT_UNMATCHED"),
    ((ProtocolMessage(role="assistant", content="", tool_calls=(
        ToolCall(id="a", name="lookup", arguments_json="{}"),
    )), ProtocolMessage(role="user", content="new")), "TOOL_RESULTS_PENDING"),
])
def test_invalid_history_never_reaches_provider(history, code):
    with pytest.raises(ValueError, match=code):
        validate_history(history)


@pytest.mark.parametrize("raw", ['{"x":1,"x":2}', '{"x":NaN}', '[1]',
                                  '{"x":Infinity}', '{"x":"' + 'a' * 16384 + '"}'])
def test_arguments_are_strict_bounded_json(raw):
    with pytest.raises(ValueError):
        ToolCall(id="a", name="lookup", arguments_json=raw)


def test_accumulator_waits_for_complete_batch_and_preserves_state():
    acc = StepAccumulator()
    acc.add(content="", calls=[{"index": 0, "id": "a", "name": "lookup",
                                "args": '{"id":'}], provider_state={"reasoning_content": "opaque"})
    acc.add(content="", calls=[{"index": 0, "args": '"x"}'}])
    step = acc.finish(lambda name, args: {"kind": name, **args})
    assert json.loads(step.tool_calls[0].arguments_json) == {"id": "x"}
    assert json.loads(step.provider_state_json)["reasoning_content"] == "opaque"
    assert len(step.actions_json) == 1


def test_bad_sibling_prevents_any_action_batch():
    acc = StepAccumulator()
    acc.add(content="prefix", calls=[
        {"index": 0, "id": "a", "name": "lookup", "args": "{}"},
        {"index": 1, "id": "b", "name": "lookup", "args": "{broken"},
    ])
    with pytest.raises(ValueError):
        acc.finish(lambda name, args: {"kind": name, **args})


def test_duplicate_ids_and_buffer_overflow_rejected():
    acc = StepAccumulator()
    acc.add(content="", calls=[{"index": n, "id": "a", "name": "lookup", "args": "{}"}
                              for n in range(2)])
    with pytest.raises(ValueError, match="TOOL_CALL_ID_DUPLICATE"):
        acc.finish(lambda name, args: {"kind": name, **args})
    with pytest.raises(ValueError, match="MODEL_RESPONSE_TOO_LARGE"):
        StepAccumulator().add(content="a" * (256 * 1024 + 1), calls=[])
