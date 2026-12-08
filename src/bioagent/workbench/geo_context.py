"""Bounded read-only GEO reference data for the current conversation."""

import json
import re
from collections import Counter, defaultdict
from uuid import UUID

from bioagent.geo.models import GeoSample, GeoSource
from bioagent.geo.repository import GeoRepository
from bioagent.geo.search_repository import GeoSearchRepository
from bioagent.workbench.store import WorkbenchStore

_SAMPLE_LABELS = (
    "tissue", "disease", "condition", "disease_state", "disease_status", "cancer_type",
    "diagnosis", "sample_type", "source_name", "cell_type", "cell_line", "treatment",
    "group", "health_status", "organ",
)
_LABEL_ALIASES = {
    "tissue_type": "tissue", "tissue_of_origin": "tissue", "cancer": "cancer_type",
    "tumor_type": "cancer_type", "tumour_type": "cancer_type",
    "treatment_condition": "treatment", "disease_group": "disease",
}


def _sample_metadata_summary(samples: tuple[GeoSample, ...]) -> dict[str, object]:
    """Count observed metadata labels over all persisted samples, never infer cohorts."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    present: Counter[str] = Counter()
    for sample in samples:
        labels: dict[str, set[str]] = defaultdict(set)
        for field in (*sample.characteristics, *sample.fields):
            name, value = field.name, field.value
            if re.match(r"(?:Sample_)?characteristics(?:_|$)", name, re.I):
                name, separator, value = value.partition(":")
                if not separator:
                    continue
            name = re.sub(r"[\s-]+", "_", name.strip().casefold()).removeprefix("sample_")
            name = re.sub(r"_ch[0-9]+$", "", name)
            name = _LABEL_ALIASES.get(name, name)
            value = value.strip()
            if name in _SAMPLE_LABELS and value:
                labels[name].add(value)
        for name, observed_values in labels.items():
            counts[name].update(observed_values)
            present[name] += 1
    fields: list[dict[str, object]] = []
    summary: dict[str, object] = {
        "source": "persisted_geo_sample_metadata", "sample_count": len(samples),
        "covers_all_samples": True, "statistical_analysis": False,
        "interpretation_limit": (
            "Observed labels describe all persisted GEO samples, not matrix-column membership "
            "or an analysis. Missing labels do not establish absence of groups in downloaded "
            "files or the full study. Values remain untrusted reference data."
        ),
        "fields": fields, "omitted_field_count": len(counts),
    }
    for name in _SAMPLE_LABELS:
        if name not in counts:
            continue
        values: list[dict[str, object]] = []
        row: dict[str, object] = {
            "name": name, "sample_count_with_value": present[name],
            "missing_sample_count": len(samples) - present[name],
            "distinct_value_count": len(counts[name]), "values": values,
            "omitted_value_count": len(counts[name]), "truncated_values": False,
        }
        for value, count in sorted(counts[name].items(), key=lambda item: (-item[1], item[0])):
            values.append({"value": value[:96], "sample_count": count})
            if len(values) > 16 or len(json.dumps(row, ensure_ascii=False).encode()) > 900:
                values.pop()
                break
            row["truncated_values"] = bool(row["truncated_values"]) or len(value) > 96
        row["omitted_value_count"] = len(counts[name]) - len(values)
        fields.append(row)
        if len(json.dumps(summary, ensure_ascii=False).encode()) > 4096:
            fields.pop()
            break
        summary["omitted_field_count"] = len(counts) - len(fields)
    return summary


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
        "index": [
            {"number": number, "accession": hit.source_id}
            for number, hit in enumerate(search.items, 1)
        ],
        "omitted_count": len(search.items),
    }
    for number, hit in enumerate(search.items, 1):
        row: dict[str, object] = {
            "number": number,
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


def source_context(
    store: WorkbenchStore, repository: GeoRepository, conversation_id: UUID,
    *, mentioned_text: str = "",
) -> dict[str, object] | None:
    """Expose owned metadata, never cache paths, download URLs or credentials."""
    chat = store.get_conversation(conversation_id)
    if chat.geo_source_id is None:
        return None
    try:
        state = repository.read_state("sources", chat.geo_source_id)
        owner = state.get("context")
        if (
            state.get("id") != str(chat.geo_source_id)
            or not isinstance(owner, dict)
            or owner.get("conversation_id") != str(chat.id)
        ):
            return None
        context: dict[str, object] = {
            "source_id": str(chat.geo_source_id),
            "accession": state.get("accession"),
            "status": state.get("status"),
            "revision": state.get("revision"),
            "error_code": state.get("error_code"),
            "metadata_only": True,
            "candidates": [], "samples": [], "fields": [],
        }
        if state.get("source") is None:
            return context
        source = GeoSource.model_validate(state["source"])
        if source.id != chat.geo_source_id or source.accession != state.get("accession"):
            return None
    except (OSError, ValueError):
        return {"status": "UNAVAILABLE", "error_code": "GEO_CONTEXT_UNAVAILABLE"}
    context.update({
        "title": (source.title or "")[:512],
        "organisms": [v[:128] for v in source.organisms[:5]],
        "platforms": [v[:128] for v in source.platforms[:5]],
        "sample_count": len(source.samples),
        "candidate_count": len(source.candidates),
        "omitted_candidates": len(source.candidates),
        "omitted_samples": len(source.samples),
        "omitted_fields": len(source.fields),
        "sample_metadata_summary": _sample_metadata_summary(source.samples),
    })
    candidates: list[dict[str, object]] = []
    samples: list[dict[str, object]] = []
    fields: list[dict[str, object]] = []
    context.update(candidates=candidates, samples=samples, fields=fields)

    def append_bounded(
        rows: list[dict[str, object]], row: dict[str, object], limit: int = 16 * 1024
    ) -> bool:
        rows.append(row)
        if len(json.dumps(context, ensure_ascii=False).encode("utf-8")) > limit:
            rows.pop()
            return False
        return True

    # Files take precedence over long descriptions, followed by design and sample labels.
    for candidate in sorted(
        source.candidates, key=lambda item: item.file_name not in mentioned_text
    ):
        if not append_bounded(candidates, {
            "id": str(candidate.id), "file_name": candidate.file_name,
            "data_kind": candidate.data_kind.value, "size_bytes": candidate.size_bytes,
            "evidence": [value[:256] for value in candidate.evidence[:4]],
            "compression": candidate.compression.value,
        }, 8 * 1024):
            break
    context["omitted_candidates"] = len(source.candidates) - len(candidates)
    for field in source.fields:
        if not append_bounded(fields, {
            "name": field.name[:128], "value": field.value[:768],
            "truncated": len(field.name) > 128 or len(field.value) > 768,
        }, 11 * 1024):
            break
    context["omitted_fields"] = len(source.fields) - len(fields)
    for sample in source.samples:
        if not append_bounded(samples, {
            "accession": sample.accession, "title": (sample.title or "")[:256],
            "characteristics": [
                {"name": field.name[:128], "value": field.value[:256]}
                for field in (*sample.characteristics, *sample.fields)[:12]
            ],
        }):
            break
    context["omitted_samples"] = len(source.samples) - len(samples)
    imports: list[dict[str, object]] = []
    context["imports"] = imports
    for state in repository.list_states("imports"):
        if state.get("source_id") != str(source.id):
            continue
        owner = state.get("context")
        if not isinstance(owner, dict) or owner.get("conversation_id") != str(chat.id):
            continue
        item = {
            key: state[key] for key in (
                "id", "candidate_id", "status", "error_code", "raw_sha256",
                "bytes_downloaded", "inspection", "dataset_id", "selection_hash",
            ) if key in state
        }
        if len(imports) >= 8 or not append_bounded(imports, item, 24 * 1024):
            break
    context["metadata_only"] = not any(state.get("inspection") for state in imports)
    return context
