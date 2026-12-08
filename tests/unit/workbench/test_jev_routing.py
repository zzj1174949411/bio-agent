import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from bioagent.config import Settings
from bioagent.control_center.usage import UsageStore
from bioagent.models.jev import JevClient, JevProbabilities, JevResult
from bioagent.models.jev_config import JevSettingsStore
from bioagent.models.store import ModelProfileStore
from bioagent.workbench.models import Message, Turn, TurnRouting, TurnStatus
from bioagent.workbench.routing import IntentRouter, RouteInputs, choose_route
from bioagent.workbench.store import WorkbenchStore


@pytest.mark.parametrize(("text", "values", "scope", "route", "reason", "deferred"), [
    ("什么是 p 值？", (.30, .01, .10), "index", "llm", "JEV_INTENT", ()),
    ("What is an MA plot?", (0, 0, 0), "none", "llm", "JEV_INTENT", ()),
    ("How do I use DESeq2?", (0, 0, 0), "none", "llm", "JEV_INTENT", ()),
    ("给出这篇论文的样本数和页码", (.70, .02, .01), "index", "rag", "JEV_INTENT", ()),
    ("Which page reports the sample size?", (.88, .02, .01), "index", "rag", "JEV_INTENT", ()),
    ("Compare methods in both papers.", (.99, .02, .01), "index", "rag", "JEV_INTENT", ()),
    ("比较这两篇论文的方法", (.99, .02, .01), "none", "clarify", "JEV_NO_LIBRARY", ()),
    ("比较这两篇论文的方法", (.99, .02, .01), "empty", "clarify",
     "JEV_NO_PUBLISHED_EVIDENCE", ()),
    ("What did I cover in our last lesson?", (.04, .95, .08), "none",
     "chat_memory", "JEV_INTENT", ()),
    ("我上次学到哪？", (.04, .95, .08), "none", "chat_memory", "JEV_INTENT", ()),
    ("找可用数据集", (.02, .05, .70), "none", "controlled", "JEV_INTENT", ()),
    ("Draft an analysis plan using DESeq2 1.50.2", (.02, .05, .20), "none",
     "controlled", "JEV_INTENT", ()),
    ("论文？", (.50, .03, .05), "index", "clarify", "JEV_UNCERTAIN", ()),
    ("比较论文方法，再生成分析计划", (.99, .05, .93), "index",
     "rag_then_workflow", "JEV_INTENT", ()),
    ("Compare the papers then draft an analysis plan", (.98, .88, .91), "index",
     "rag_then_workflow", "JEV_INTENT", ("personal_memory",)),
    ("回顾我的笔记，并引用论文方法", (.98, .95, .05), "index",
     "rag", "JEV_INTENT", ("personal_memory",)),
    ("回顾我的笔记并搜索数据集", (.02, .95, .97), "index",
     "controlled", "JEV_INTENT", ("personal_memory",)),
    ("引用论文方法然后下载数据", (.98, .03, .92), "index",
     "rag", "JEV_INTENT", ("execution",)),
])
def test_fixed_intent_cases(text, values, scope, route, reason, deferred):
    now = datetime.now(UTC)
    turn = Turn(
        id=uuid4(), conversation_id=uuid4(), client_request_id=uuid4(), created_at=now,
        updated_at=now, knowledge_base_ids=(uuid4(),) if scope != "none" else (),
        knowledge_revisions=(uuid4(),) if scope == "index" else (),
    )
    user = Message(
        id=uuid4(), conversation_id=turn.conversation_id, turn_id=turn.id,
        role="user", content=text, created_at=now, updated_at=now,
    )
    result = choose_route(
        RouteInputs(turn, user, True, True),
        TurnRouting(source="legacy", reason_code="JEV_PENDING"),
        JevResult("jev-1.14.0", JevProbabilities(
            needs_literature=values[0], needs_personal_memory=values[1],
            requests_execution=values[2],
        ), {"input_tokens": 12, "output_tokens": 2}),
    )
    assert (result.route, result.reason_code, result.deferred) == (route, reason, deferred)


def test_configuration_and_turn_stores_use_their_own_databases(tmp_path):
    class Keys:
        def set(self, ref, value):
            self.ref, self.value = ref, value

        def get(self, ref):
            assert ref == self.ref
            return self.value

        def delete(self, ref):
            pytest.fail("fixture does not rotate its key")

    def mock(request):
        body = json.loads(request.content)
        assert request.headers["authorization"] == "Bearer independent-db-token"
        assert body["model"] == "jev-1.13.0"
        return httpx.Response(200, json={
            "model": body["model"], "answers": {
                key: {"type": "noul", "noul": 0.04} for key in body["questions"]
            },
            "usage": {"input_tokens": 14, "output_tokens": 2},
        })

    with (
        ModelProfileStore(
            tmp_path / "model-config.sqlite", Settings(_env_file=None), Keys(),
        ) as owner,
        WorkbenchStore(tmp_path / "turns.sqlite") as turns,
        UsageStore(tmp_path / "usage.sqlite") as usage,
    ):
        settings = JevSettingsStore(owner)
        key = settings.set_credential(1, SecretStr("independent-db-token"))
        configured = settings.update(key.revision, enabled=True, model="jev-1.13.0")
        chat = turns.create_conversation(turns.create_project("p").id, "c")
        turn = turns.begin_turn(chat.id, uuid4(), "Hello", None)
        turn = turns.update_turn(turn.id, TurnStatus.RUNNING)
        user, = turns.list_messages(chat.id).items
        router = IntentRouter(settings, JevClient(httpx.MockTransport(mock)), usage)
        routed = asyncio.run(router.route(turns, RouteInputs(turn, user, False, False),
                                          chat.project_id))
        assert routed is not None and routed.routing is not None
        assert routed.routing.route == "llm"
        assert routed.routing.config_revision == configured.revision
        assert usage.query()["total"] == 1
