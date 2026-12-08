from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from bioagent.tools.registry import ToolRegistry
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.turns import ConfiguredChatFactory


def test_registered_volcano_outputs_are_exposed_when_requesting_analysis(tmp_path):
    snapshot = TurnModelSnapshot(provider="deepseek", model="fixture",
        base_url="https://api.deepseek.com", revision=1,
        structured_method="function_calling", thinking="disabled")
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "analysis")
        turn = store.begin_turn(chat.id, uuid4(), "做一下差异表达分析，画一下火山图", snapshot)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        factory = ConfiguredChatFactory(SimpleNamespace(), workbench=store)
        tools = factory._chat_tools()
        request = factory._request(snapshot, {}, store.context_messages(chat.id), [], [], tools)
        system = "\n".join(str(message.content) for message in request.prompt()
                           if message.type == "system")
        description = next(tool["function"]["description"] for tool in tools
                           if tool["function"]["name"] == "plan_analysis")
        spec = ToolRegistry(Path(__file__).resolve().parents[3]).get("deseq2")
        for artifact in ("figures/volcano_plot.png", "figures/volcano_plot.pdf"):
            assert artifact in spec.required_artifacts
            assert artifact in system
            assert artifact in description
        assert "statistical execution" in system
