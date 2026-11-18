"""Bounded read-only GEO reference data for the current conversation."""

import json
from uuid import UUID

from bioagent.geo.search_repository import GeoSearchRepository
from bioagent.workbench.store import WorkbenchStore


def catalog_context(
    store: WorkbenchStore, repository: GeoSearchRepository, conversation_id: UUID
) -> dict[str, object] | None:
    chat = store.get_conversation(conversation_id)
    if chat.geo_search_id is None:
        return None
    try:
        search = repository.read(chat.geo_search_id)
    except (OSError, ValueError):
        return {"status": "UNAVAILABLE", "items": [], "error_code": "GEO_CONTEXT_UNAVAILABLE"}
    if search.conversation_id != chat.id or search.owner_token_sha256 is not None:
        return None
    rows: list[dict[str, object]] = []
    context: dict[str, object] = {
        "search_id": str(search.id),
        "revision": search.revision,
        "status": search.status.value,
        "query": search.query.model_dump(mode="json", exclude_none=True),
        "result_count": len(search.items),
        "total": search.total,
        "error_code": search.error_code,
        "catalog_only": True,
        "requires_raw_counts_inspection": True,
        "items": rows,
        "omitted_count": len(search.items),
    }
    for hit in search.items:
        row: dict[str, object] = {
            "accession": hit.source_id,
            "title": hit.title[:512],
            "summary": hit.summary[:768] if hit.summary else None,
            "organisms": list(hit.organisms[:5]),
            "platforms": list(hit.platforms[:5]),
            "sample_count": hit.sample_count,
            "analysis_readiness": hit.analysis_readiness.value,
            "source_uri": hit.source_uri,
        }
        rows.append(row)
        context["omitted_count"] = len(search.items) - len(rows)
        if len(json.dumps(context, ensure_ascii=False).encode("utf-8")) > 16 * 1024:
            rows.pop()
            context["omitted_count"] = len(search.items) - len(rows)
            break
    return context
