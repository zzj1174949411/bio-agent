"""Local PDF intake and persisted knowledge assessment reports."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.knowledge_routes import read_pdfs
from bioagent.knowledge.assessment_models import Dataset, Submission
from bioagent.knowledge.store import KnowledgeError

router = APIRouter(prefix="/api/v1/knowledge", tags=["Knowledge assessments"])
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]

EXAMPLE = {
    "schema_version": "knowledge-assessment.v1",
    "name": "合成示例",
    "questions": [
        {
            "id": "q1", "question": "示例文献的质控温度是多少？",
            "reference_answer": "20 °C", "reference_claims": ["质控温度为 20 °C"],
            "answerable": True, "category": "数值与单位",
        },
        {"id": "q2", "question": "示例文献是否给出复测日期？", "answerable": False},
    ],
}


@router.get("/assessment-datasets/example")
def example() -> JSONResponse:
    return JSONResponse(
        EXAMPLE, headers={"Content-Disposition": "attachment; filename=assessment-example.json"}
    )


@router.get("/assessment-datasets")
def datasets(deps: Deps) -> dict[str, Any]:
    return {"items": deps.knowledge_assessment.store.datasets()}


@router.post("/assessment-datasets", status_code=201)
def import_dataset(payload: Dataset, deps: Deps) -> dict[str, Any]:
    return deps.knowledge_assessment.store.import_dataset(payload)


@router.get("/assessment-models")
def models(deps: Deps) -> dict[str, Any]:
    return {"items": deps.knowledge_assessment.models()}


@router.get("/assessments")
def assessments(
    deps: Deps, limit: Annotated[int, Query(ge=1, le=50)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return deps.knowledge_assessment.store.history(limit, offset)


@router.post("/assessments", status_code=202)
async def submit(
    deps: Deps, options: Annotated[str, Form(max_length=8192)],
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> dict[str, Any]:
    try:
        request = Submission.model_validate_json(options)
    except ValidationError:
        raise KnowledgeError("REQUEST_INVALID") from None
    if request.mode == "indexed" and files:
        raise KnowledgeError("REQUEST_INVALID")
    pdfs = await read_pdfs(files or []) if request.mode != "indexed" else []
    return await run_in_threadpool(deps.knowledge_assessment.submit, request, pdfs)


@router.get("/assessments/{key}")
def assessment(key: UUID, deps: Deps) -> dict[str, Any]:
    return deps.knowledge_assessment.store.get(str(key))


@router.post("/assessments/{key}/cancel")
async def cancel(key: UUID, deps: Deps) -> dict[str, Any]:
    return await deps.knowledge_assessment.cancel(str(key))


@router.post("/assessments/{key}/resume")
def resume(key: UUID, deps: Deps) -> dict[str, Any]:
    return deps.knowledge_assessment.resume(str(key))
