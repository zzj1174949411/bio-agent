"""Derive model history once; never duplicate public copies of native answers."""

import json
from collections import OrderedDict
from typing import TYPE_CHECKING
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from bioagent.workbench.harness.contracts import ProtocolMessage, strict_object
from bioagent.workbench.harness.protocol import validate_history
from bioagent.workbench.models import Message

if TYPE_CHECKING:
    from bioagent.workbench.store import WorkbenchStore


def history(store: "WorkbenchStore", messages: tuple[Message, ...]) -> tuple[ProtocolMessage, ...]:
    turns: OrderedDict[UUID, list[Message]] = OrderedDict()
    for message in messages:
        turns.setdefault(message.turn_id, []).append(message)
    output: list[ProtocolMessage] = []
    for identity, rows in turns.items():
        groups = store.harness.groups(identity)
        if not groups:
            output.extend(ProtocolMessage(role=m.role, content=m.content) for m in rows)
            continue
        chunks = list(groups)
        final = groups[-1][1][-1]
        for m in rows:
            if m.role == "assistant" and (
                final.role == "assistant" and not final.tool_calls and final.content == m.content
            ):
                continue
            with store._lock:
                event = store._db.execute(
                    "SELECT seq FROM events WHERE conversation_id=? "
                    "AND json_extract(record,'$.payload.message_id')=? ORDER BY seq DESC LIMIT 1",
                    (str(m.conversation_id), str(m.id))).fetchone()
            if event is None:
                raise ValueError("CONTEXT_RECORD_SEQUENCE_MISSING")
            chunks.append((event[0], (ProtocolMessage(role=m.role, content=m.content),)))
        # Keep each assistant + results group contiguous. Approval user inputs can
        # arrive during execution, but precede the next model step in this ordering.
        output.extend(item for _, group in sorted(chunks, key=lambda item: item[0])
                      for item in group)
    validate_history(tuple(output))
    return tuple(output)


def to_messages(items: tuple[ProtocolMessage, ...]) -> list[BaseMessage]:
    validate_history(items)
    result: list[BaseMessage] = []
    for item in items:
        if item.role == "assistant":
            result.append(AIMessage(content=item.content, tool_calls=[{
                "id": call.id, "name": call.name, "args": strict_object(call.arguments_json),
                "type": "tool_call",
            } for call in item.tool_calls], additional_kwargs=(
                json.loads(item.provider_state_json) if item.provider_state_json else {})))
        elif item.role == "tool":
            result.append(ToolMessage(content=item.content, tool_call_id=str(item.tool_call_id)))
        else:
            cls = SystemMessage if item.role == "system" else HumanMessage
            result.append(cls(content=item.content))
    return result
