"""End-to-end tests for the local stdio AIDD molecular audit MCP server."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessageChunk

from bioagent.extensions.gateway import ToolGateway
from bioagent.extensions.mcp_client import McpClientAdapter
from bioagent.extensions.models import McpServerConfig
from bioagent.extensions.policy import ToolPolicy, arguments_hash
from bioagent.extensions.store import SkillStore
from bioagent.models.profiles import ModelProfile
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_TRAINING_CSV,
    AiddAuditError,
    audit_single_smiles,
    load_training_index_from_csv_text,
)
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.tool_loop import ToolLoop
from bioagent.workbench.turns import ConfiguredChatFactory, TurnService

ROOT = Path(__file__).resolve().parents[2]


def test_audit_single_smiles_covers_recommend_pains_ood_leakage_and_invalid() -> None:
    index = load_training_index_from_csv_text(DEMO_ABL1_TRAINING_CSV)

    # 1. Close Imatinib ethyl analog -> IN_DOMAIN + RECOMMEND
    good = audit_single_smiles(
        "Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1",
        molecule_id="ABL1_IMATINIB_ET",
        training_index=index,
        predicted_pic50=8.15,
        redock_rmsd=0.38,
    )
    assert good["status"] == "completed"
    assert good["result"]["decision"] == "RECOMMEND"
    assert good["result"]["applicability_domain"] == "IN_DOMAIN"
    assert good["result"]["pains_clean"] is True

    # 2. Exact training-set structure in permuted SMILES -> REJECT_TRAINING_OVERLAP
    leak = audit_single_smiles(
        "CN1CCN(Cc2ccc(C(=O)Nc3ccc(C)c(Nc4nccc(-c5cccnc5)n4)c3)cc2)CC1",
        molecule_id="ABL1_LEAK",
        training_index=index,
    )
    assert leak["result"]["decision"] == "REJECT_TRAINING_OVERLAP"
    assert leak["result"]["in_training_set"] is True
    assert "TRAINING_SET_LEAKAGE" in leak["result"]["audit_flags"]

    # 3. Quinone PAINS alert -> REJECT_PAINS
    pains = audit_single_smiles(
        "O=C1C=CC(=O)C=C1CCc1ccccc1",
        molecule_id="QUINONE_TRAP",
        training_index=index,
    )
    assert pains["result"]["decision"] == "REJECT_PAINS"
    assert pains["result"]["pains_clean"] is False
    assert "PAINS_ALERT" in pains["result"]["audit_flags"]

    # 4. Aliphatic acid with high predicted pIC50 -> REJECT_OOD + HIGH_SCORE_OUT_OF_DOMAIN_RISK
    ood = audit_single_smiles(
        "CCCCCCCCCCCC(=O)O",
        molecule_id="OOD_TRAP",
        training_index=index,
        predicted_pic50=8.42,
    )
    assert ood["result"]["decision"] == "REJECT_OOD"
    assert ood["result"]["applicability_domain"] == "OUT_OF_DOMAIN"
    assert "HIGH_SCORE_OUT_OF_DOMAIN_RISK" in ood["result"]["audit_flags"]

    # 5. Unbalanced ring SMILES -> REJECT_QC
    bad = audit_single_smiles("C1CC(O)N", molecule_id="MALFORMED", training_index=index)
    assert bad["result"]["decision"] == "REJECT_QC"
    assert "INVALID_SMILES" in bad["result"]["audit_flags"]

    # 6. Invalid thresholds raise deterministic AiddAuditError
    with pytest.raises(AiddAuditError, match="AIDD_THRESHOLDS_INVALID"):
        audit_single_smiles(
            "Cc1ccccc1",
            in_domain_threshold=0.20,
            borderline_threshold=0.50,
        )


def test_configured_aidd_mcp_server_requires_approval_and_hides_local_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    training_csv = tmp_path / "abl1_train.csv"
    candidates_csv = tmp_path / "abl1_candidates.csv"
    output_dir = tmp_path / "audit_out"

    training_csv.write_text(DEMO_ABL1_TRAINING_CSV, encoding="utf-8")
    candidates_csv.write_text(
        "molecule_id,smiles,predicted_pic50,redock_rmsd\n"
        "CAND_GOOD,Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,8.15,0.38\n"
        "CAND_LEAK,CN1CCN(Cc2ccc(C(=O)Nc3ccc(C)c(Nc4nccc(-c5cccnc5)n4)c3)cc2)CC1,8.20,0.34\n"
        "CAND_OOD,CCCCCCCCCCCC(=O)O,8.42,0.85\n"
        "CAND_PAINS,O=C1C=CC(=O)C=C1CCc1ccccc1,7.55,0.72\n",
        encoding="utf-8",
    )

    server = McpServerConfig(
        id=uuid4(),
        label="AIDD Molecule Audit",
        transport="stdio",
        stdio={
            "executable": sys.executable,
            "argv": (
                str(ROOT / "examples" / "mcp" / "aidd_audit_server.py"),
                "--candidates",
                str(candidates_csv),
                "--training",
                str(training_csv),
                "--output-dir",
                str(output_dir),
            ),
            "cwd": str(ROOT),
        },
    )
    store = SkillStore(tmp_path / "extensions.sqlite")
    workbench = WorkbenchStore(tmp_path / "workbench.sqlite")

    async def exercise() -> None:
        project = workbench.create_project("AIDD MCP fixture")
        chat = workbench.create_conversation(project.id, "ABL1 candidate audit")
        async with McpClientAdapter() as adapter:
            await adapter.connect(server)
            gateway = ToolGateway(store, adapter, workbench)
            descriptors = await gateway.refresh_server_tools(server)
            by_name = {d.tool_name: d for d in descriptors}
            assert set(by_name) == {
                "aidd_molecule_audit",
                "aidd_audit_smiles",
                "aidd_eval_splits",
                "aidd_audit_md_mmpbsa",
            }
            assert by_name["aidd_molecule_audit"].policy is ToolPolicy.CONFIRM
            assert by_name["aidd_audit_smiles"].policy is ToolPolicy.CONFIRM
            assert by_name["aidd_eval_splits"].policy is ToolPolicy.CONFIRM
            assert by_name["aidd_audit_md_mmpbsa"].policy is ToolPolicy.CONFIRM

            profile = ModelProfile(
                id=uuid4(),
                label="test",
                credential_ref="fixture",
                provider="ollama",
                model="fixture",
                base_url="http://localhost:11434",
                revision=1,
                structured_method="function_calling",
                thinking="default",
            )
            profiles = Mock()
            profiles.request_config.return_value = (profile, None)
            bound_tools = []
            observed_tool_messages: list[str] = []

            class Model:
                def bind_tools(self, tools):
                    bound_tools[:] = tools
                    return self

                async def astream(self, messages, **kwargs):
                    for message in messages:
                        if message.content.startswith("[UNTRUSTED TOOL RESULT"):
                            observed_tool_messages.append(message.content)
                            assert '"status": "completed"' in message.content
                            assert '"mode": "configured_files"' in message.content
                            assert '"recommended": 1' in message.content
                            assert '"training_overlap_excluded": 1' in message.content
                            assert '"pains_excluded": 1' in message.content
                            assert '"ood_excluded": 1' in message.content
                            assert "CAND_GOOD" in message.content
                            assert "CAND_OOD" in message.content
                            # Local absolute filesystem paths must never leak into tool output.
                            assert str(tmp_path) not in message.content
                            assert str(candidates_csv) not in message.content
                            assert str(output_dir) not in message.content
                            yield AIMessageChunk(
                                content="AIDD 审计完成：仅 CAND_GOOD 推荐进入对接复筛。"
                            )
                            return
                    yield AIMessageChunk(
                        content="",
                        tool_call_chunks=[
                            {
                                "name": "mcp_call",
                                "args": '{"tool_name":"aidd_molecule_audit","arguments":{}}',
                                "id": "call-aidd-1",
                                "index": 0,
                            }
                        ],
                    )

            monkeypatch.setattr("bioagent.models.adapters.ChatOllama", Mock(return_value=Model()))
            service = TurnService(
                workbench,
                ConfiguredChatFactory(profiles, gateway=gateway),
                tool_loop=ToolLoop(gateway, store),
                gateway=gateway,
            )

            async def wait_for_status(turn_id, expected):
                async with asyncio.timeout(15):
                    while True:
                        state = workbench.get_turn(turn_id)
                        assert state.status != TurnStatus.FAILED, state.error_code
                        if state.status == expected:
                            return state
                        await asyncio.sleep(0.01)

            await service.start()
            try:
                turn = await service.submit(chat.id, uuid4(), "请审计当前 ABL1 候选库", profile.id)
                waiting = await wait_for_status(turn.id, TurnStatus.WAITING_USER)
                approval = waiting.pending_tool_call
                assert approval is not None
                assert approval["qualified_name"] == by_name["aidd_molecule_audit"].qualified_name
                assert approval["arguments_hash"] == arguments_hash({})
                assert not any(
                    event.kind == "action.completed" for event in workbench.list_events(chat.id)
                )

                schema = next(
                    t["function"] for t in bound_tools if t["function"]["name"] == "mcp_call"
                )
                assert set(schema["parameters"]["properties"]["tool_name"]["enum"]) == {
                    "aidd_molecule_audit",
                    "aidd_audit_smiles",
                    "aidd_eval_splits",
                    "aidd_audit_md_mmpbsa",
                }

                pending = waiting.pending_input
                assert pending is not None
                await service.respond(
                    turn.id, pending.request_id, pending.revision, "clarify", "approve"
                )
                await wait_for_status(turn.id, TurnStatus.COMPLETED)

                assert len(observed_tool_messages) == 1
                assert (output_dir / "manifest.json").is_file()
                assert (output_dir / "aidd_audit_results.csv").is_file()
                assert workbench.list_messages(chat.id).items[0].content.startswith("AIDD 审计完成")

                # Also verify direct single-SMILES audit via connected MCP adapter
                single_result = await adapter.call_tool(
                    str(server.id),
                    "aidd_audit_smiles",
                    {
                        "smiles": "O=C1C=CC(=O)C=C1CCc1ccccc1",
                        "molecule_id": "CHAT_QUINONE",
                    },
                )
                assert single_result.is_error is False
                single_payload = single_result.structured_content
                assert isinstance(single_payload, dict)
                assert single_payload["status"] == "completed"
                assert single_payload["result"]["decision"] == "REJECT_PAINS"
                assert str(tmp_path) not in json.dumps(single_payload)
            finally:
                await service.close()

    try:
        asyncio.run(exercise())
    finally:
        store.close()
        workbench.close()


def test_demo_mode_aidd_mcp_server_works_without_file_args() -> None:
    server = McpServerConfig(
        id=uuid4(),
        label="AIDD Demo Audit",
        transport="stdio",
        stdio={
            "executable": sys.executable,
            "argv": (str(ROOT / "examples" / "mcp" / "aidd_audit_server.py"),),
            "cwd": str(ROOT),
        },
    )

    async def exercise() -> None:
        async with McpClientAdapter() as adapter:
            await adapter.connect(server)
            batch_result = await adapter.call_tool(str(server.id), "aidd_molecule_audit", {})
            assert batch_result.is_error is False
            batch_payload = batch_result.structured_content
            assert isinstance(batch_payload, dict)
            assert batch_payload["status"] == "completed"
            assert batch_payload["mode"] == "demo_abl1_cohort"
            assert batch_payload["counts"]["input_molecules"] == 10
            assert batch_payload["counts"]["recommended"] == 2
            assert batch_payload["counts"]["training_overlap_excluded"] == 1
            assert batch_payload["counts"]["pains_excluded"] == 2
            assert batch_payload["counts"]["ood_excluded"] == 1
            assert batch_payload["artifacts_written"] == []

            inline_result = await adapter.call_tool(
                str(server.id),
                "aidd_audit_smiles",
                {
                    "smiles": "CCCCCCCCCCCC(=O)O",
                    "molecule_id": "DEMO_OOD",
                    "predicted_pic50": 8.5,
                },
            )
            assert inline_result.is_error is False
            inline_payload = inline_result.structured_content
            assert isinstance(inline_payload, dict)
            assert inline_payload["status"] == "completed"
            assert inline_payload["mode"] == "demo_abl1_cohort"
            assert inline_payload["result"]["decision"] == "REJECT_OOD"
            assert "HIGH_SCORE_OUT_OF_DOMAIN_RISK" in inline_payload["result"]["audit_flags"]

            # Layer 1: Split evaluation & Source-Split attribution demo
            eval_result = await adapter.call_tool(str(server.id), "aidd_eval_splits", {})
            assert eval_result.is_error is False
            eval_payload = eval_result.structured_content
            assert isinstance(eval_payload, dict)
            assert eval_payload["status"] == "completed"
            assert eval_payload["architecture_inversion"]["detected"] is True
            assert eval_payload["architecture_inversion"]["source_shift_best_model"] == "Morgan3_RF"

            # Layer 3: MD stability & MM-GBSA physical audit demo
            md_result = await adapter.call_tool(str(server.id), "aidd_audit_md_mmpbsa", {})
            assert md_result.is_error is False
            md_payload = md_result.structured_content
            assert isinstance(md_payload, dict)
            assert md_payload["status"] == "completed"
            assert md_payload["evidence_boundary"]["short_md_warning"] is True
            assert md_payload["evidence_boundary"]["net_charge_comparability_caution"] is True

    asyncio.run(exercise())
