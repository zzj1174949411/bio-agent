import json

import pytest

from bioagent.knowledge.assessment_models import Dataset, Question
from bioagent.knowledge.assessment_scoring import bind_anchors, ranking, validate_judgment
from bioagent.knowledge.store import KnowledgeError


def test_document_ranks_deduplicate_and_use_only_first_six_chunks():
    assert ranking(["a", "a", "b", "b", "x", "x", "c"], {"b", "c"}) == (0.5, 0.5)
    assert ranking(["x"], {"b"}) == (0.0, 0.0)
    assert ranking(["x"], set()) is None


def test_questions_are_versioned_without_index_uuids():
    data = {
        "schema_version": "knowledge-assessment.v1",
        "name": "Example",
        "questions": [{"id": "q1", "question": "How many?", "reference_answer": "Two"}],
    }
    assert Dataset.model_validate(data).questions[0].answerable is None
    data["questions"].append(data["questions"][0].copy())
    with pytest.raises(ValueError, match="DUPLICATE"):
        Dataset.model_validate(data)


def test_quote_matches_verified_page_only_and_ambiguity_is_unbound():
    digest = "a" * 64
    question = Question.model_validate({
        "id": "one", "question": "Where?", "reference_answer": "Here",
        "evidence": [{"source_sha256": digest, "page": 2, "quote": "real   source"}],
    })
    sources = {digest: {
        "document_id": "doc", "index_revision": "index", "pages": {2: ["A real source."]},
    }}
    status, refs = bind_anchors(question, sources)
    assert status == "VERIFIED"
    assert refs[0]["document_id"] == "doc" and refs[0]["page"] == 2
    sources[digest]["pages"][2] = ["A real source.", "Another real source."]
    assert bind_anchors(question, sources) == ("QUOTE_AMBIGUOUS", [])
    assert bind_anchors(question, {}) == ("SOURCE_NOT_SELECTED", [])


def judgment(**changes):
    return {
        "correctness": None, "faithfulness": None, "covered_claims": None,
        "supported_citations": None, "unsupported_claims": None, "numbers_and_units": None,
        "abstention": None, "reason": "Reference and context are insufficient.", **changes,
    }


def test_judgment_preserves_unknown_and_reference_answer_without_facts():
    row = Question(id="one", question="Where?", reference_answer="Here")
    value = validate_judgment(json.dumps(judgment()), row, [])
    assert value["correctness"] is None and value["covered_claims"] is None
    with pytest.raises(KnowledgeError, match="JUDGMENT_INVALID"):
        validate_judgment(json.dumps(judgment(covered_claims=[])), row, [])


@pytest.mark.parametrize("changes", [
    {"covered_claims": [True]}, {"covered_claims": [2]}, {"covered_claims": [1, 1]},
    {"supported_citations": ["unknown"]}, {"abstention": "incorrect"},
    {"correctness": float("nan")}, {"unknown": True},
])
def test_judgment_rejects_forged_and_out_of_scope_grades(changes):
    row = Question(id="one", question="Where?", reference_claims=("Here",))
    with pytest.raises(KnowledgeError, match="JUDGMENT_INVALID"):
        validate_judgment(json.dumps(judgment(**changes)), row, ["verified-ref"])
