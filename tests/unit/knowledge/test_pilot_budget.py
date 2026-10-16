import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage

from bioagent.knowledge.store import KnowledgeError

scripts = Path(__file__).parents[3] / "scripts"
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("pilot_budget", scripts / "run_literature_pilot.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_global_reservation_survives_restart_and_unknown_failure_stops(tmp_path):
    ledger = module.Ledger(tmp_path / "ledger.json")
    number = ledger.reserve([HumanMessage("bounded input")], 2000)
    reopened = module.Ledger(ledger.path)
    assert reopened.data["calls"][0]["status"] == "RESERVED_UNKNOWN"
    assert reopened.data["calls"][0]["usage"] is None
    ledger.finish(number, "MODEL_TIMEOUT")
    reopened = module.Ledger(ledger.path)
    with pytest.raises(KnowledgeError, match="PILOT_GLOBAL_BUDGET_STOP"):
        reopened.reserve([HumanMessage("no retry")], 2000)


def test_global_call_and_input_output_limits_are_checked_before_send(tmp_path):
    ledger = module.Ledger(tmp_path / "ledger.json")
    for _ in range(50):
        ledger.reserve([HumanMessage("a" * 32000)], 2000)
    assert sum(c["input_bytes"] for c in ledger.data["calls"]) == 1600000
    with pytest.raises(KnowledgeError):
        ledger.reserve([HumanMessage("one more")], 2000)
    for text, limit in [("a" * 32001, 2000), ("small", 2001)]:
        fresh = module.Ledger(tmp_path / (str(limit) + ".json"))
        with pytest.raises(KnowledgeError):
            fresh.reserve([HumanMessage(text)], limit)
        assert not fresh.data["calls"]


def test_reference_crossing_chunk_boundary_requires_complete_exact_coverage():
    first = "First verified original fact. "
    second = "Second verified original condition."
    chunks = [
        SimpleNamespace(id=1, text=first, element_id="e", locations=[SimpleNamespace(page=2)]),
        SimpleNamespace(id=2, text=second, element_id="e", locations=[SimpleNamespace(page=2)]),
    ]
    reference = {"quote": first + second, "element_id": "e", "page": 2}
    assert module.reference_chunks(chunks, reference) == chunks
    with pytest.raises(KnowledgeError, match="PILOT_REFERENCE_NOT_IN_CHUNK"):
        module.reference_chunks(chunks[:1], reference)
