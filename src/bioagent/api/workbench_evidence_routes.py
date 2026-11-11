"""Owner-bound evidence APIs; these capabilities grant no execution permission."""

from uuid import UUID

from fastapi import APIRouter, Request

from bioagent.api.workbench_routes import Deps, _knowledge
from bioagent.knowledge.evidence import EvidenceService
from bioagent.knowledge.evidence_models import BundleCreate, EvidenceBundle

router = APIRouter(prefix="/api/v1/workbench", tags=["Evidence bundles"])


@router.post(
    "/conversations/{conversation_id}/evidence-bundles",
    response_model=EvidenceBundle,
    status_code=201,
)
def create_bundle(
    conversation_id: UUID, payload: BundleCreate, request: Request, deps: Deps
) -> EvidenceBundle:
    return EvidenceService(_knowledge(conversation_id, request, deps)).create(
        conversation_id, payload
    )


@router.get(
    "/conversations/{conversation_id}/evidence-bundles/{bundle_id}", response_model=EvidenceBundle
)
def get_bundle(
    conversation_id: UUID, bundle_id: UUID, request: Request, deps: Deps
) -> EvidenceBundle:
    return EvidenceService(_knowledge(conversation_id, request, deps)).get(
        conversation_id, bundle_id
    )
