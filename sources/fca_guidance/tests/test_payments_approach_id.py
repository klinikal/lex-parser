"""The payments Approach Document has its own id; the number FG17/6 (a different, unheld paper) never reaches it (#165)."""

import pytest

from gateway import registry, verbs
from gateway.adapters import guidance
from sources.fca_guidance.documents import DOCUMENTS, UnresolvableReference, former_id_note, resolve

SLUG = "fca-payments-approach"


def test_the_document_has_its_own_id_and_reference_and_records_version_8():
    doc = DOCUMENTS[SLUG]
    assert "fca-fg17-6" not in DOCUMENTS
    assert doc.reference == "Payment Services and Electronic Money – Our Approach"
    assert doc.version == "May 2026 (version 8)" and doc.published == "2026-05-01"
    assert resolve(doc.reference) is doc and resolve(SLUG) is doc


def test_the_old_id_still_resolves_to_it():
    assert resolve("fca-fg17-6") is DOCUMENTS[SLUG] and resolve(" FCA-FG17-6 ") is DOCUMENTS[SLUG]
    assert guidance.resolve("fca-fg17-6") == (SLUG, None)
    assert guidance.resolve("fca-fg17-6, paragraph 8.12") == (SLUG, "paragraph 8.12")
    detected = registry.detect("fca-fg17-6, paragraph 8.12")
    assert (detected[0].NAME, detected[1], detected[2]) == ("guidance", SLUG, "paragraph 8.12")


def test_a_lookup_by_the_old_id_carries_a_hint_naming_the_document(monkeypatch):
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", guidance.GUIDANCE_DIR / "nowhere")  # not cached: the hint still rides
    for answer in (verbs.get("fca-fg17-6, paragraph 8.12"), verbs.validate("fca-fg17-6", provision="8.12", source="guidance")):
        assert answer["source"] == "guidance"
        assert "Payment Services and Electronic Money – Our Approach" in answer["hint"] and SLUG in answer["hint"]
    assert "fca-fg17-6" not in (verbs.get(f"{SLUG}, paragraph 8.12")["hint"] or "")
    assert former_id_note("FG17/6") is None and former_id_note("FG24/6") is None


@pytest.mark.parametrize("reference", ["FG17/6", "fg17-6", "FG 17 6", "FG17-6", "fca fg17 6", "FG17/6, paragraph 8.12", "FG17/6 10.7"])
def test_the_number_fg17_6_is_not_held_and_never_returns_the_approach_document(reference):
    head = reference.split(",")[0].split(" 10.7")[0]
    with pytest.raises(UnresolvableReference):
        resolve(head)
    assert guidance.resolve(reference) is None
    found = registry.detect(reference)
    assert found is None or found[1] != SLUG
    answer = verbs.get(reference, source="guidance")
    assert answer["status"] != "ok" and not answer["provisions"]
