"""Review candidates before publication, with one durable, tool-free repair."""

import asyncio
import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from httpx import HTTPError
from langchain_core.messages import HumanMessage, SystemMessage
from openai import APIError
from pydantic import Field, field_validator

from bioagent.models.call_budget import reserved_request
from bioagent.models.usage import tracked_stream
from bioagent.services.research import ResearchService
from bioagent.workbench.harness.budget import output_options
from bioagent.workbench.harness.claims import EvidenceResolver, FactReference, check_numeric_fact
from bioagent.workbench.harness.contracts import AssistantStep, Frozen, strict_object
from bioagent.workbench.models import Message, TurnStatus, WorkbenchError
from bioagent.workbench.store import WorkbenchStore


class AnswerCandidate(Frozen):
    facts: tuple[FactReference, ...] = Field(max_length=16)
    interpretation: str = Field(max_length=4096)
    limitations: tuple[str, ...] = Field(max_length=8)

    @field_validator("interpretation")
    @classmethod
    def text_size(cls, value: str) -> str:
        if len(value.encode()) > 8192:
            raise ValueError("INTERPRETATION_TOO_LARGE")
        return value

    @field_validator("limitations")
    @classmethod
    def limitation_size(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(len(v.encode()) > 512 for v in values):
            raise ValueError("LIMITATION_TOO_LARGE")
        return values


def evidence_catalog(
    research: ResearchService | None,
    chat_id: UUID,
    *,
    targets: tuple[UUID, ...] = (),
    resolver: EvidenceResolver | None = None,
) -> dict[str, Any]:
    """Enumerate explicit IDs. A failed reference is never replaced with latest()."""
    if research is None:
        return {"runs": [], "facts": [], "errors": []}
    facts: list[dict[str, Any]] = []
    runs, errors = [], []
    resolver = resolver or EvidenceResolver(research, chat_id)
    available = research.history(chat_id)
    selected = []
    if targets:
        for identity in targets[:16]:
            try:
                selected.append(research.read(chat_id, identity))
            except ValueError:
                errors.append(f"{identity}:EVIDENCE_NOT_FOUND")
    elif len(available) == 1:
        selected = list(available)
    else:
        # Ambiguous scope is not permission to substitute the newest run.
        errors.append("TARGET_RUN_REQUIRED")
    for run in selected:
        runs.append({"run_id": str(run.id), "status": run.status})
        if run.status != "COMPLETED":
            errors.append(f"{run.id}:EVIDENCE_RUN_NOT_COMPLETED")
            continue
        names = {item.name: item.sha256 for item in run.artifacts}
        specs: list[tuple[str, str, str | None, str, str | None]] = []
        if run.plan.kind == "paper":
            specs.extend(
                ("differential.csv", field, "12759", unit, "BasalvsLP")
                for field, unit in [
                    ("logFC", "log2"),
                    ("AveExpr", "log2_CPM"),
                    ("PValue", "probability"),
                    ("FDR", "probability"),
                ]
            )
            specs.extend(
                ("figure-comparisons.json", field, None, "count", None)
                for field in ("matched_targets", "paper_targets")
            )
        specs.extend(
            ("analysis_summary.json", field, None, "count", None)
            for field in ("samples", "input_genes", "retained_genes")
        )
        for artifact, field, row, unit, contrast in specs:
            if artifact not in names:
                continue
            try:
                ref = FactReference.model_validate(
                    dict(
                        chat_id=chat_id,
                        run_id=run.id,
                        artifact=artifact,
                        artifact_sha256=names[artifact],
                        field=field,
                        row_key=row,
                        value="0",
                        unit=unit,
                        comparison=contrast,
                        numerator="Basal" if contrast else None,
                        denominator="LP" if contrast else None,
                        direction="lower" if field == "logFC" else None,
                    )
                )
                value = resolver.resolve(ref)
                facts.append(
                    ref.model_copy(update={"value": value["value"]}).model_dump(mode="json")
                )
            except (ValueError, OSError, KeyError, StopIteration) as error:
                errors.append(f"{run.id}:{getattr(error, 'code', str(error))}")
    return {
        "runs": runs,
        "facts": facts[:16],
        "errors": list(dict.fromkeys(errors))[:16],
        "omitted_runs": len(available) - len(selected),
        "omitted_facts": max(0, len(facts) - 16),
        "read_entry": "/api/v1/workbench/conversations/" + str(chat_id) + "/research",
    }


def candidate_instruction(catalog: dict[str, Any]) -> str:
    return (
        "Final research response must be one JSON AnswerCandidate with exactly facts, "
        "interpretation, limitations. facts use the supplied explicit references and named "
        "fields, never positional summary arrays. Never emit checked=true. "
        "Interpretation is unverified; do not infer absolute expression from fold change. "
        "FDR is TREAT BH for the registered Law paper, not ebayes_fdr. "
        "Pending runs have no completed results. No markdown fences. Schema: "
        + json.dumps(AnswerCandidate.model_json_schema(), ensure_ascii=False)
        + "\nRead-only evidence catalog: "
        + json.dumps(catalog, ensure_ascii=False)
    )


def target_runs(text: str) -> tuple[UUID, ...]:
    return tuple(
        dict.fromkeys(
            UUID(value)
            for value in re.findall(
                r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", text
            )
        )
    )


def needs_facts(text: str) -> bool:
    """Scope the contract to result requests, not all turns in a research chat."""
    if re.search(
        r"是什么|什么意思|定义|解释概念|\bwhat (is|does)\b", text, flags=re.IGNORECASE
    ) and not re.search(r"结果|产物|本次|这次", text):
        return False
    return bool(
        re.search(
            r"Clu|FDR|logFC|log2|Basal|结果|产物|复现|运行|完成|差异|显著|比较方向|"
            r"\b(results?|artifacts?|fold.change|p.value|reproduc|completed|run)\b",
            text,
            flags=re.IGNORECASE,
        )
    )


class Finalizer:
    def __init__(self, store: WorkbenchStore, research: ResearchService | None):
        self.store, self.research = store, research

    def review(
        self,
        turn_id: UUID,
        step: AssistantStep,
        *,
        targets: tuple[UUID, ...] | None = None,
        scientific: bool | None = None,
    ) -> dict[str, Any]:
        turn = self.store.get_turn(turn_id)
        user = next(
            (
                m.content
                for m in reversed(self.store.context_messages(turn.conversation_id))
                if m.turn_id == turn_id and m.role == "user"
            ),
            "",
        )
        if scientific is None:
            try:
                shape = strict_object(step.content, 32768)
            except ValueError:
                shape = {}
            scientific = (
                needs_facts(user) or {"facts", "interpretation", "limitations"} <= shape.keys()
            )
        resolver = EvidenceResolver(self.research, turn.conversation_id) if self.research else None
        fixed_targets = targets
        targets = targets if targets is not None else target_runs(user)
        catalog = (
            evidence_catalog(
                self.research, turn.conversation_id, targets=targets, resolver=resolver
            )
            if scientific
            else {"runs": [], "facts": [], "errors": []}
        )
        candidate: AnswerCandidate | None = None
        facts: list[dict[str, Any]] = []
        errors: list[str] = []
        if scientific:
            try:
                candidate = AnswerCandidate.model_validate(strict_object(step.content, 32768))
                if not candidate.facts:
                    errors.append("FACT_REFERENCES_REQUIRED")
            except ValueError:
                errors.append("ANSWER_SCHEMA_INVALID")
            if candidate:
                for ref in candidate.facts:
                    try:
                        if self.research is None:
                            raise ValueError("EVIDENCE_NOT_FOUND")
                        if targets and ref.run_id not in targets:
                            raise ValueError("TARGET_RUN_MISMATCH")
                        if fixed_targets == ():
                            raise ValueError("TARGET_RUN_REQUIRED")
                        assert resolver is not None
                        authority = resolver.resolve(ref)
                        check = check_numeric_fact(ref, authoritative=authority)
                        errors.extend(check.errors)
                        # Always render canonical evidence, including in fallback.
                        facts.append(authority)
                    except (ValueError, OSError, KeyError, StopIteration) as error:
                        errors.append(getattr(error, "code", str(error)))
            if errors and not facts and candidate is None:
                for raw in catalog["facts"]:
                    try:
                        assert self.research is not None
                        assert resolver is not None
                        facts.append(resolver.resolve(FactReference.model_validate(raw)))
                    except (ValueError, OSError, KeyError):
                        continue
            if not facts:
                errors.extend(catalog["errors"] or ["NO_VERIFIABLE_FACTS"])
        elif len(step.content.encode()) > 16384:
            errors.append("MESSAGE_TOO_LARGE")
        scope = targets
        if fixed_targets is None and not scope:
            if candidate and candidate.facts:
                scope = tuple(dict.fromkeys(ref.run_id for ref in candidate.facts))
            elif len(catalog["runs"]) == 1:
                scope = (UUID(catalog["runs"][0]["run_id"]),)
        return dict(
            version="answer-review.v1",
            step_id=step.step_id,
            candidate_hash=sha256(step.content.encode()).hexdigest(),
            candidate=step.content,
            facts=facts,
            errors=list(dict.fromkeys(errors)),
            interpretation=candidate.interpretation if candidate and not errors else "",
            limitations=list(candidate.limitations) if candidate and not errors else [],
            scientific=scientific,
            catalog=catalog,
            target_run_ids=[str(identity) for identity in scope],
        )

    @staticmethod
    def render(review: dict[str, Any]) -> str:
        if not review["scientific"] and not review["errors"]:
            return str(review["candidate"])
        lines = ["已核对的事实（checked_facts，仅以下结构化字段）："]
        for value in review["facts"]:
            ref = value["reference"]
            detail = f"{ref['field']} = {value['value']} {value['unit']}"
            if value.get("comparison"):
                detail += f"；{value['comparison']} = {value['numerator']} − {value['denominator']}"
            if ref["field"] == "logFC":
                from decimal import Decimal

                direction = (
                    "更低"
                    if Decimal(value["value"]) < 0
                    else ("更高" if Decimal(value["value"]) > 0 else "相等")
                )
                detail += f"；{value['numerator']} 相对 {value['denominator']} {direction}"
            if ref["field"] == "FDR" and value.get("method") == "TREAT BH":
                detail += "；TREAT BH FDR"
            lines.append(
                f"- {detail}。来源 run={ref['run_id']} / {ref['artifact']}"
                f" / row={ref['row_key']} / SHA256={ref['artifact_sha256']}"
            )
        if not review["facts"]:
            lines.append("没有可核验的完成结果。")
        if review["interpretation"]:
            lines.extend(
                [
                    "",
                    "未验证解释（unverified_interpretation，未作科学正确性证明）：",
                    review["interpretation"],
                ]
            )
        if review["errors"]:
            lines.extend(["", "未解决项（rejected）：", *review["errors"]])
        if review["limitations"]:
            lines.extend(["", "局限：", *review["limitations"]])
        text = "\n".join(lines)
        if len(text.encode()) > 16384:
            # Drop whole optional sections; never slice numbers or protocol JSON.
            reduced = dict(
                review,
                interpretation="",
                limitations=[],
                errors=["DISPLAY_LIMIT_EXCEEDED: see registered run artifacts"],
            )
            if len(review["facts"]) > 8:
                reduced["facts"] = review["facts"][:8]
            return Finalizer.render(reduced)
        return text

    def save_review(self, turn_id: UUID, review: dict[str, Any]) -> None:
        review["display"] = self.render(review)
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            self.store.harness._running(turn)
            existing = db.execute(
                "SELECT record FROM harness_reviews WHERE step_id=?", (review["step_id"],)
            ).fetchone()
            if existing:
                return
            db.execute(
                "INSERT INTO harness_reviews(step_id,turn_id,record,final_hash) VALUES (?,?,?,?)",
                (
                    review["step_id"],
                    str(turn_id),
                    json.dumps(review, ensure_ascii=False),
                    sha256(review["display"].encode()).hexdigest(),
                ),
            )
            self.store._insert_event(
                db,
                turn.conversation_id,
                turn_id,
                "harness.review.completed",
                {
                    "step_id": review["step_id"],
                    "phase": "initial",
                    "status": "rejected"
                    if review["errors"]
                    else "checked_facts"
                    if review["facts"]
                    else "unverified_interpretation",
                    "checked_facts": len(review["facts"]),
                    "unverified_interpretation": bool(review["interpretation"]),
                    "errors": review["errors"],
                },
            )

    async def repair(self, turn_id: UUID, review: dict[str, Any], prepared: Any) -> AssistantStep:
        turn = self.store.get_turn(turn_id)
        if prepared is None or prepared.answer_model is None:
            raise WorkbenchError("REPAIR_MODEL_UNAVAILABLE")
        if turn.model_snapshot is not None and prepared.snapshot != turn.model_snapshot:
            raise WorkbenchError("REPAIR_MODEL_CHANGED")
        with self.store._lock:
            original = self.store._db.execute(
                "SELECT snapshot FROM harness_attempts WHERE id=? AND turn_id=?",
                (review["step_id"], str(turn_id)),
            ).fetchone()
        frozen = json.loads(original[0]) if original else {}
        instructions = [
            SystemMessage(content=message["content"])
            for message in frozen.get("messages", [])
            if message.get("role") == "system"
        ]
        prompt = [
            *instructions,
            SystemMessage(content=turn.agent_instructions),
            SystemMessage(content=candidate_instruction(review["catalog"])),
            HumanMessage(
                content=json.dumps(
                    {
                        "candidate": review["candidate"],
                        "errors": review["errors"],
                        "authoritative": review["facts"],
                    },
                    ensure_ascii=False,
                )
            ),
        ]
        options = output_options(prepared.snapshot, 4096, native=True)
        snapshot = {
            "model": prepared.snapshot.model_dump(mode="json"),
            "tools": [],
            "messages": [
                {"role": "system" if isinstance(m, SystemMessage) else "user", "content": m.content}
                for m in prompt
            ],
            "options": options,
        }
        identity = self.store.harness.reserve_request(turn_id, snapshot, purpose="repair")
        content = ""
        try:
            with reserved_request(identity):
                async with asyncio.timeout(self.store.harness.remaining_seconds(turn_id)):
                    async for chunk in tracked_stream(
                        prepared.answer_model.astream(prompt, **options),
                        source="agent_chat",
                        task_id=str(turn_id),
                    ):
                        if getattr(chunk, "tool_calls", ()) or getattr(
                            chunk, "tool_call_chunks", ()
                        ):
                            raise ValueError("REPAIR_TOOLS_FORBIDDEN")
                        if not isinstance(chunk.content, str):
                            raise ValueError("ANSWER_SCHEMA_INVALID")
                        content += chunk.content
                        if len(content.encode()) > 32768:
                            raise ValueError("ANSWER_TOO_LARGE")
                        if getattr(chunk, "response_metadata", {}).get("finish_reason") in {
                            "length",
                            "content_filter",
                        }:
                            raise ValueError("MODEL_RESPONSE_INCOMPLETE")
            step = AssistantStep(step_id=identity, content=content)
            self.store.harness.settle_step(identity, step)
            self.store.harness.finish_request(identity, "SUCCEEDED")
            return step
        except BaseException:
            self.store.harness.finish_request(identity, "FAILED")
            raise

    async def finish(self, turn_id: UUID, step: AssistantStep, prepared: Any) -> bool:
        turn = self.store.get_turn(turn_id)
        if turn.status != TurnStatus.RUNNING or turn.cancel_requested:
            return False
        with self.store._lock:
            prior = self.store._db.execute(
                "SELECT record FROM harness_reviews WHERE step_id=?", (step.step_id,)
            ).fetchone()
            repaired = self.store._db.execute(
                "SELECT 1 FROM harness_attempts WHERE turn_id=? AND purpose='repair'",
                (str(turn_id),),
            ).fetchone()
            initial = self.store._db.execute(
                "SELECT r.record FROM harness_reviews r JOIN harness_steps s ON s.id=r.step_id "
                "WHERE r.turn_id=? ORDER BY s.seq LIMIT 1",
                (str(turn_id),),
            ).fetchone()
        root = json.loads(initial[0]) if initial else None
        targets = (
            tuple(UUID(value) for value in root["target_run_ids"])
            if (root and root["step_id"] != step.step_id)
            else None
        )
        # The first durable review owns both scope and review mode. A repair
        # cannot escape scientific validation by dropping its JSON structure.
        scientific = root["scientific"] if root else None
        cached = json.loads(prior[0]) if prior else None
        review = (
            cached
            if cached and (scientific is None or cached["scientific"] == scientific)
            else self.review(turn_id, step, targets=targets, scientific=scientific)
        )
        self.save_review(turn_id, review)
        if review["scientific"] and review["errors"] and not repaired:
            try:
                step = await self.repair(turn_id, review, prepared)
                review = self.review(
                    turn_id,
                    step,
                    targets=tuple(UUID(value) for value in review["target_run_ids"]),
                    scientific=review["scientific"],
                )
                self.save_review(turn_id, review)
            except (ValueError, TimeoutError, APIError, HTTPError) as error:
                # No retry: the durable reservation consumes the single repair.
                code = getattr(error, "code", None)
                review["errors"].append(
                    code if isinstance(code, str) else "REPAIR_FAILED_" + type(error).__name__
                )
                review["interpretation"] = ""
        return self.publish(turn_id, review)

    def publish(self, turn_id: UUID, review: dict[str, Any]) -> bool:
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            chat = self.store.get_conversation(turn.conversation_id)
            if (
                turn.status != TurnStatus.RUNNING
                or turn.cancel_requested
                or chat.deleted
                or (self.store.get_project(chat.project_id).deleted)
            ):
                return False
            row = db.execute(
                "SELECT * FROM harness_reviews WHERE step_id=? AND turn_id=?",
                (review["step_id"], str(turn_id)),
            ).fetchone()
            if row is None or row["published"]:
                return False
            root = db.execute(
                "SELECT r.record FROM harness_reviews r JOIN harness_steps s ON s.id=r.step_id "
                "WHERE r.turn_id=? ORDER BY s.seq LIMIT 1",
                (str(turn_id),),
            ).fetchone()
            if review["scientific"] != json.loads(root[0])["scientific"]:
                raise WorkbenchError("REVIEW_MODE_MISMATCH")
            step_row = db.execute(
                "SELECT record FROM harness_steps WHERE id=?", (review["step_id"],)
            ).fetchone()
            step = AssistantStep.model_validate_json(step_row[0])
            if sha256(step.content.encode()).hexdigest() != review["candidate_hash"]:
                raise WorkbenchError("REVIEW_CANDIDATE_CHANGED")
            # Re-read every exact reference inside the publication transaction.
            # A changed artifact never silently resolves to a different run.
            verified = []
            resolver = (
                EvidenceResolver(self.research, turn.conversation_id) if self.research else None
            )
            for value in review["facts"]:
                try:
                    assert self.research is not None
                    assert resolver is not None
                    fresh = resolver.resolve(FactReference.model_validate(value["reference"]))
                    if fresh != value:
                        raise ValueError("EVIDENCE_REVISION_CHANGED")
                    verified.append(value)
                except (ValueError, OSError, KeyError):
                    review["errors"].append("EVIDENCE_REVISION_CHANGED")
                    review["interpretation"] = ""
            review["facts"] = verified
            text = self.render(review)
            review["display"] = text
            self.store._insert_event(
                db,
                turn.conversation_id,
                turn_id,
                "harness.review.completed",
                {
                    "step_id": review["step_id"],
                    "phase": "final",
                    "status": "rejected"
                    if review["errors"]
                    else "checked_facts"
                    if verified
                    else "unverified_interpretation",
                    "checked_facts": len(verified),
                    "unverified_interpretation": bool(review["interpretation"]),
                    "errors": review["errors"],
                },
            )
            db.execute(
                "UPDATE harness_reviews SET published=1,record=?,final_hash=? "
                "WHERE step_id=? AND published=0",
                (
                    json.dumps(review, ensure_ascii=False),
                    sha256(text.encode()).hexdigest(),
                    review["step_id"],
                ),
            )
            now = datetime.now(UTC)
            self.store._insert_message(
                db,
                Message(
                    id=uuid4(),
                    conversation_id=turn.conversation_id,
                    turn_id=turn_id,
                    role="assistant",
                    content=text,
                    partial=False,
                    created_at=now,
                    updated_at=now,
                ),
            )
            self.store._change_turn(db, turn, TurnStatus.COMPLETED)
            return True
