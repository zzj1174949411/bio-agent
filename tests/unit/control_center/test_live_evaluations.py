import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from bioagent.control_center.evaluations import EvaluationError, EvaluationStore
from bioagent.control_center.live_evaluations import LiveEvaluationService, LiveRequest


def request(**changes):
    data = dict(
        target="agent",
        model_profile_id=str(uuid4()),
        expected_revision=1,
        dataset={
            "dataset_id": "demo",
            "kind": "synthetic_example",
            "questions": [
                {"id": "one", "question": "hello", "category": "answer", "rubric": "answer"},
                {"id": "two", "question": "hi", "category": "answer", "rubric": "answer"},
            ],
        },
        max_calls=1,
        input_max_bytes=24000,
        output_max_tokens=200,
    )
    return LiveRequest.model_validate({**data, **changes})


class Profiles:
    def get(self, identity):
        from bioagent.models.profiles import ModelProfile

        return ModelProfile(
            id=identity,
            label="fixture",
            provider="ollama",
            model="fixture",
            base_url="http://localhost:11434",
            revision=1,
            thinking="disabled",
            structured_method="function_calling",
        )


def test_preflight_limit_and_restart_do_not_call_models(tmp_path):
    with EvaluationStore(tmp_path / "results.sqlite") as results:
        service = LiveEvaluationService(tmp_path / "jobs.sqlite", results, Profiles(), None, None)
        payload = request()
        preflight = service.preflight(payload)
        assert preflight["question_count"] == 2 and preflight["reserved_calls"] == 1
        assert service.list()["total"] == 0
        with pytest.raises(EvaluationError):
            service.preflight(request(expected_revision=2))
        service.close_store()


def test_budget_idempotency_and_full_denominator(tmp_path):
    async def exercise():
        with EvaluationStore(tmp_path / "results.sqlite") as results:
            service = LiveEvaluationService(
                tmp_path / "jobs.sqlite", results, Profiles(), None, None
            )
            calls = []

            async def run_question(*args):
                calls.append(args)
                return dict(status="COMPLETED", answer="hello", reason=None, citations=[])

            service._question = run_question
            payload = request()
            preflight = service.preflight(payload)
            identity = uuid4()
            first = await service.submit(payload, preflight["sha256"], identity)
            duplicate = await service.submit(payload, preflight["sha256"], identity)
            assert duplicate["id"] == first["id"]
            await service.wait(first["id"])
            job = service.get(first["id"])
            assert job["status"] == "COMPLETED" and job["calls"] == 1
            assert len(calls) == 1 and [r["status"] for r in job["rows"]] == [
                "COMPLETED",
                "NOT_RUN",
            ]
            assert results.get(job["result_id"])["total"] == 2
            await service.close()
            service.close_store()

    asyncio.run(exercise())


def test_queue_cancel_and_crash_recovery_keep_denominator(tmp_path):
    async def exercise():
        with EvaluationStore(tmp_path / "r.sqlite") as results:
            service = LiveEvaluationService(tmp_path / "j.sqlite", results, Profiles(), None, None)
            entered = asyncio.Event()

            async def block(*args):
                entered.set()
                await asyncio.Event().wait()

            service._question = block
            payload = request()
            prepared = service.preflight(payload)
            first = await service.submit(payload, prepared["sha256"], uuid4())
            await entered.wait()
            queued = await service.submit(payload, prepared["sha256"], uuid4())
            with pytest.raises(EvaluationError, match="EVALUATION_QUEUE_FULL"):
                await service.submit(payload, prepared["sha256"], uuid4())
            await service.cancel(queued["id"])
            assert queued["id"] not in service._tasks
            assert service.get(queued["id"])["calls"] == 0
            assert results.get(service.get(queued["id"])["result_id"])["total"] == 2
            await service.cancel(first["id"])
            crashed = service.get(first["id"])
            crashed.update(id=str(uuid4()), status="RUNNING", result_id=None)
            crashed["rows"][0]["status"] = "RUNNING"
            service._save(crashed)
            await service.close()
            service.close_store()
            recovered = LiveEvaluationService(
                tmp_path / "j.sqlite", results, Profiles(), None, None
            )
            job = recovered.get(crashed["id"])
            assert job["status"] == "INTERRUPTED" and job["calls"] == 1
            assert results.get(job["result_id"])["counts"] == {"FAILED": 1, "NOT_RUN": 1}
            # Simulate a crash after result publication, before the job ID was persisted.
            count = results.list()["total"]
            job["result_id"] = None
            recovered._publish(job)
            assert results.list()["total"] == count
            recovered.close_store()

    asyncio.run(exercise())


def test_rag_freezes_sources_and_does_not_send_references(tmp_path):
    class DeepSeekProfiles(Profiles):
        def get(self, identity):
            return (
                super()
                .get(identity)
                .model_copy(
                    update={
                        "provider": "deepseek",
                        "base_url": "https://api.deepseek.com",
                        "model": "deepseek-v4-flash",
                    }
                )
            )

    async def exercise():
        base, doc, parse, index = uuid4(), uuid4(), uuid4(), uuid4()
        document = dict(
            id=str(doc),
            status="READY",
            source_sha256="a" * 64,
            published_revision=str(parse),
            index_revision=str(index),
        )
        answers = Mock()
        answers.engine.store.documents.return_value = [document]
        asks = []

        async def submit(payload):
            asks.append(payload)
            return SimpleNamespace(
                id=uuid4(), status="COMPLETED", answer="answer", error_code=None, citations=[]
            )

        answers.submit = submit
        payload = request(
            target="rag",
            dataset={
                "schema_version": "rag-live.v1",
                "dataset_id": "rag",
                "knowledge_base_ids": [str(base)],
                "questions": [
                    {
                        "id": "q",
                        "question": "question",
                        "category": "method_synthesis",
                        "rubric": "SECRET_RUBRIC",
                        "reference_claims": ["SECRET_GOLDEN"],
                    }
                ],
            },
        )
        with EvaluationStore(tmp_path / "r.sqlite") as results:
            service = LiveEvaluationService(
                tmp_path / "j.sqlite", results, DeepSeekProfiles(), None, answers
            )
            prepared = service.preflight(payload)
            document["index_revision"] = str(uuid4())
            with pytest.raises(EvaluationError, match="EVALUATION_PREFLIGHT_CHANGED"):
                await service.submit(payload, prepared["sha256"], uuid4())
            document["index_revision"] = str(index)
            job = await service.submit(payload, prepared["sha256"], uuid4())
            await service.wait(job["id"])
            assert len(asks) == 1
            assert asks[0].evaluation.sources[0].index_revision == index
            assert "SECRET_" not in asks[0].model_dump_json()
            assert results.get(service.get(job["id"])["result_id"])["rows"][0][
                "reference_claims"
            ] == ["SECRET_GOLDEN"]

            async def failed(*args):
                return dict(status="FAILED", answer=None, reason="EVIDENCE_STALE", citations=[])

            service._question = failed
            failed_job = await service.submit(payload, prepared["sha256"], uuid4())
            await service.wait(failed_job["id"])
            assert service.get(failed_job["id"])["status"] == "FAILED"
            assert service.get(failed_job["id"])["error_code"] == "EVIDENCE_STALE"

            async def cancelled(*args):
                return dict(status="CANCELLED", answer=None, reason="ASK_CANCELLED", citations=[])

            service._question = cancelled
            cancelled_job = await service.submit(payload, prepared["sha256"], uuid4())
            await service.wait(cancelled_job["id"])
            assert service.get(cancelled_job["id"])["status"] == "CANCELLED"
            # Cancelling a job also cancels its currently running RAG Ask.
            del service._question
            running = SimpleNamespace(id=uuid4(), status="RUNNING")
            entered = asyncio.Event()

            async def submit_running(_):
                entered.set()
                return running

            answers.submit = submit_running
            answers.get.return_value = running
            answers.cancel = AsyncMock()
            current = await service.submit(payload, prepared["sha256"], uuid4())
            await entered.wait()
            await service.cancel(current["id"])
            answers.cancel.assert_awaited_once_with(str(running.id))
            await service.close()
            service.close_store()

    asyncio.run(exercise())


def test_cancellation_and_restart_never_resume_or_overwrite(tmp_path):
    async def exercise():
        with EvaluationStore(tmp_path / "r.sqlite") as results:
            service = LiveEvaluationService(tmp_path / "j.sqlite", results, Profiles(), None, None)
            entered = asyncio.Event()

            async def block(*args):
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    return dict(
                        status="COMPLETED", answer="late response", reason=None, citations=[]
                    )

            service._question = block
            payload = request(max_calls=2)
            job = await service.submit(payload, service.preflight(payload)["sha256"], uuid4())
            await entered.wait()
            await service.cancel(job["id"])
            await service.wait(job["id"])
            after = service.get(job["id"])
            assert after["status"] == "CANCELLED" and after["calls"] == 1
            assert after["rows"][0]["status"] == "CANCELLED"
            assert after["rows"][1]["status"] == "NOT_RUN"
            await service.close()
            service.close_store()
            reopened = LiveEvaluationService(tmp_path / "j.sqlite", results, Profiles(), None, None)
            assert reopened.get(job["id"])["status"] == "CANCELLED"
            reopened.close_store()

    asyncio.run(exercise())
