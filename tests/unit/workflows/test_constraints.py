from pathlib import Path

import pytest

from bioagent.tools.registry import ToolRegistry
from bioagent.workflows.capabilities import CapabilityCatalog
from bioagent.workflows.constraints import ToolConstraint, check_tool, requested_tool

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("constraint", "input_kind", "code", "selected"),
    [
        ({"tool_id": "edgeR"}, "raw_counts", "TOOL_UNAVAILABLE", None),
        ({"tool_id": "fake"}, "raw_counts", "TOOL_UNKNOWN", None),
        ({"tool_id": "deseq2", "version": "0.0.1"}, "raw_counts", "TOOL_VERSION_UNAVAILABLE", None),
        ({"tool_id": "deseq2", "revision": "f" * 64}, "raw_counts", "TOOL_REVISION_CHANGED", None),
        ({"tool_id": "deseq2"}, "tpm", "TOOL_INPUT_UNSUPPORTED", None),
        ({"tool_id": "deseq2"}, "raw_counts", None, "deseq2"),
        ({"tool_id": "edgeR", "mode": "preferred"}, "raw_counts", "TOOL_UNAVAILABLE", "deseq2"),
        ({"mode": "auto"}, "raw_counts", None, "deseq2"),
    ],
)
def test_resolve_constraint(constraint, input_kind, code, selected) -> None:
    catalog = CapabilityCatalog(ToolRegistry(ROOT).get("deseq2"), "1.50.2")
    result = check_tool(catalog, ToolConstraint.model_validate(constraint), input_kind)
    assert result.reason == code
    assert (result.selected.id if result.selected else None) == selected


@pytest.mark.parametrize(
    ("goal", "mode", "tool_id", "version"),
    [
        ("用edgeR分析这份数据", "required", "edger", None),
        ("必须使用 DESeq2 1.50.2 分析", "required", "deseq2", "1.50.2"),
        ("使用 DESeq2 v1.50.2分析", "required", "deseq2", "1.50.2"),
        ("Prefer edgeR if available", "preferred", "edger", None),
        ("指定工具：example-v2", "required", "example-v2", None),
        ("不用 edgeR，改用 DESeq2", "required", "deseq2", None),
        ("用 edgeR，不要使用 DESeq2", "required", "edger", None),
        ("Use edgeR. Do not use DESeq2.", "required", "edger", None),
    ],
)
def test_explicit_tool_from_message(goal, mode, tool_id, version) -> None:
    request = requested_tool(goal)
    assert request is not None
    assert (request.mode, request.tool_id, request.version) == (mode, tool_id, version)


def test_general_comparison_remains_automatic() -> None:
    assert requested_tool("Compare AD and Control") is None
    assert requested_tool("DESeq2 和 edgeR 有什么区别？") is None
