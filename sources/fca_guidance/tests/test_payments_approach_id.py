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


NOT_HELD_HINT = ("FG17/6 is a different FCA paper (the 2017 guidance on politically exposed persons) and it is not held. "
                 "If the payments and e-money Approach Document was meant, its id is 'fca-payments-approach'.")


@pytest.mark.parametrize("reference", ["FG17/6", "fg17-6", "FG 17 6, paragraph 8.12", "FG17/6 10.7", "FG17-6"])
def test_fg17_6_is_not_held_with_a_reason_and_a_hint(reference, tmp_path, monkeypatch):
    for answer in (verbs.get(reference), verbs.validate(reference, source="guidance")):
        assert answer["status"] == "not_found" and answer["result"]["reason"] == "not_held" and answer["hint"] == NOT_HELD_HINT
        assert not answer["provisions"]
    # an empty corpus: FG25/3 and the Financial Crime Guide mention FG17/6, so with them built a search finds real text
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    searched = verbs.search([reference], source="guidance")
    assert searched["status"] == "not_found" and searched["result"]["reason"] == "not_held" and searched["hint"] == NOT_HELD_HINT


def test_a_search_for_fg17_6_returns_a_held_document_that_mentions_it(tmp_path, monkeypatch):
    import json

    unit = {"id": "p1.2", "number": "1.2", "label": "paragraph 1.2", "text": "We first produced guidance in 2017 (FG17/6).", "points": []}
    data = {"document": {"slug": "fca-fg25-3", "reference": DOCUMENTS["fca-fg25-3"].reference, "title": "t", "issuer": "FCA",
                         "doc_type": "finalised_guidance", "legal_weight": "non_binding_guidance",
                         "lifecycle": {"status": "in_force"}, "tags": None},
            "articles": [{"id": "s1", "label": "Chapter 1", "paragraphs": [unit]}]}
    path = tmp_path / "fca" / "fca-fg25-3.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    assert verbs.get("FG17/6")["result"]["reason"] == "not_held"
    searched = verbs.search(["FG17/6"], source="guidance")
    assert searched["status"] == "ok" and [p["label"] for p in searched["provisions"]] == ["paragraph 1.2"]


def test_the_old_id_is_noted_in_document_scopes_and_on_an_ok_answer(tmp_path, monkeypatch):
    import json

    unit = {"id": "p1.1", "number": "1.1", "label": "paragraph 1.1", "text": "Firms must safeguard funds.", "points": []}
    data = {"document": {"slug": SLUG, "reference": DOCUMENTS[SLUG].reference, "title": "t", "issuer": "FCA",
                         "doc_type": "finalised_guidance", "legal_weight": "non_binding_guidance",
                         "lifecycle": {"status": "in_force"}, "tags": None},
            "articles": [{"id": "s1", "label": "Chapter 1", "paragraphs": [unit]}]}
    path = tmp_path / "fca" / f"{SLUG}.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    got = verbs.get("fca-fg17-6, paragraph 1.1")
    assert got["status"] == "ok" and SLUG in got["hint"] and "former id" in got["hint"]
    assert "former id" not in (verbs.get(f"{SLUG}, paragraph 1.1")["hint"] or "")
    for answer in (verbs.search(["safeguard"], document="fca-fg17-6"), verbs.define("safeguard", document="fca-fg17-6")):
        assert "former id" in (answer["hint"] or ""), answer["status"]


def test_the_not_cached_hint_suggests_the_new_id(monkeypatch):
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", guidance.GUIDANCE_DIR / "nowhere")
    hint = verbs.get("fca-fg17-6, paragraph 8.12")["hint"]
    assert "ingest with ref='fca-payments-approach, paragraph 8.12'" in hint
    assert "ref='fca-fg17-6" not in hint


def test_a_former_slug_may_not_be_a_live_slug_or_a_generated_one():
    import dataclasses

    from sources.fca_guidance import documents as registry_module

    live = DOCUMENTS[SLUG]
    for clash in ("fca-fg24-6", "FCA-FCG", SLUG):
        bad = dataclasses.replace(live, former_slugs=(clash,))
        monkeypatched = {**DOCUMENTS, SLUG: bad}
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(registry_module, "DOCUMENTS", monkeypatched)
            with pytest.raises(ValueError, match="former slug"):
                registry_module._check_former_slugs()
    # the id a registered reference generates (a document whose reference is FG17/6 would own fca-fg17-6)
    twin = dataclasses.replace(DOCUMENTS["fca-fg24-6"], slug="fca-twin", reference="FG17/6")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(registry_module, "DOCUMENTS", {**DOCUMENTS, "fca-twin": twin})
        with pytest.raises(ValueError, match="former slug"):
            registry_module._check_former_slugs()
