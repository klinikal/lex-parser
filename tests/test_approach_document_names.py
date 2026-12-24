"""The names people give the payments Approach Document resolve to it; a second claimant makes the name ambiguous."""

import json

import pytest

from common import instrument_aliases
from gateway import registry, verbs
from gateway.adapters import guidance

SLUG = "fca-payments-approach"
NAMES = ["Approach Document", "FCA Approach Document", "Payment Services Approach Document", "payments approach document",
         "PSRs Approach Document", "Payment Services and Electronic Money Approach Document"]


@pytest.fixture
def held(tmp_path, monkeypatch):
    unit = {"id": "p10.7", "number": "10.7", "label": "paragraph 10.7", "text": "Firms must safeguard funds.", "points": []}
    data = {"document": {"slug": SLUG, "reference": "Payment Services and Electronic Money – Our Approach", "title": "Payment Services and Electronic Money – Our Approach",
                         "issuer": "FCA", "doc_type": "finalised_guidance", "legal_weight": "non_binding_guidance",
                         "lifecycle": {"status": "in_force"}, "tags": None},
            "articles": [{"id": "s10", "label": "Chapter 10", "paragraphs": [unit]}]}
    (tmp_path / "fca").mkdir()
    (tmp_path / "fca" / f"{SLUG}.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    return tmp_path


@pytest.mark.parametrize("name", NAMES + [n.upper() for n in NAMES] + [f" {n.lower()}. " for n in NAMES])
def test_every_name_resolves_to_the_document(held, name):
    adapter, document_id, label = registry.detect(name)
    assert (adapter.NAME, document_id, label) == ("guidance", SLUG, None)
    got = verbs.get(name)
    assert got["status"] == "ok" and {p["document_id"] for p in got["provisions"]} == {SLUG}
    checked = verbs.validate(name, source="guidance")
    assert checked["status"] == "ok" and checked["result"]["exists"] is True
    searched = verbs.search(["safeguard"], document=name)
    assert searched["status"] == "ok" and {p["document_id"] for p in searched["provisions"]} == {SLUG}
    # guidance has no glossary: define scoped to the document says so (the name was resolved, or it would refuse the scope)
    defined = verbs.define("safeguard", document=name)
    assert defined["status"] == "unsupported" and defined["result"]["reason"] == "no_glossary"
    assert verbs.define("safeguard", document="Not A Held Document")["status"] != "unsupported"


@pytest.mark.parametrize("name", NAMES)
def test_a_name_with_a_pinpoint(held, name):
    for ref in (f"{name} 10.7", f"{name}, paragraph 10.7"):
        got = verbs.get(ref)
        assert got["status"] == "ok" and [p["id"] for p in got["provisions"]] == ["p10.7"], ref
    assert verbs.get(name, provision="10.7")["provisions"][0]["id"] == "p10.7"


def test_fg17_6_is_still_not_held(held):
    got = verbs.get("FG17/6")
    assert got["status"] == "not_found" and got["result"]["reason"] == "not_held"


def test_a_second_document_claiming_the_name_makes_it_ambiguous(held, monkeypatch):
    other = {"source": "guidance", "document_id": "fca-fg24-6", "aliases": ["Approach Document"]}
    (held / "fca" / "fca-fg24-6.json").write_text((held / "fca" / f"{SLUG}.json").read_text(), encoding="utf-8")
    monkeypatch.setattr(guidance, "_paths", lambda: {SLUG: held / "fca" / f"{SLUG}.json", "fca-fg24-6": held / "fca" / "fca-fg24-6.json"})
    base = list(instrument_aliases.documents())
    monkeypatch.setattr(instrument_aliases, "documents", lambda: [*base, other])
    got = verbs.get("Approach Document")
    assert got["status"] == "ambiguous"
    assert {c["document_id"] for c in got["result"]["candidates"]} == {SLUG, "fca-fg24-6"}
    assert verbs.get(SLUG)["status"] == "ok"  # by id it is never ambiguous


QUESTIONS = ["what do firms need to do under section 19 of FSMA here",
             "safeguarding of client funds under section 19 of the payment rules",
             "what are the safeguarding requirements under regulation 23 of the payment regulations",
             "how are customer funds protected under article 7 of the e-money rules",
             "what does article 59 of MiCA say about crypto asset service providers",
             "complaints handling duties of payment firms under regulation 101 explained simply",
             "what must firms report about major incidents under article 19 of DORA",
             "firms must safeguard relevant funds under regulation 23 here please explain",
             "customer due diligence duties under regulation 28 of the money laundering rules",
             "record keeping obligations under section 12 for authorised payment firms"]


def test_a_nine_to_twelve_word_question_is_not_a_short_citation():
    for question in QUESTIONS:
        assert 9 <= len(question.split()) <= 12, question
        assert verbs._citation_shaped(question) is False, question
    assert verbs._citation_shaped("FSMA section 19") is True


@pytest.mark.documents
def test_those_questions_still_return_hits_on_the_real_cache():
    from common.paths import OUTPUT_DIR

    if not (OUTPUT_DIR / "uk").is_dir():
        pytest.skip("no cached UK output")
    for question in QUESTIONS:
        answer = verbs.search([question], mode="auto", limit=3)
        assert answer["status"] == "ok" and answer["result"]["total"] > 0, question


@pytest.mark.documents
def test_a_long_act_title_with_a_pinpoint_still_resolves():
    from common.paths import OUTPUT_DIR

    if not (OUTPUT_DIR / "uk" / "uksi-2001-544.json").exists():
        pytest.skip("uksi/2001/544 not cached")
    got = verbs.get("Financial Services and Markets Act 2000 (Regulated Activities) Order 2001 article 60")
    assert got["status"] == "ok" and got["provisions"][0]["document_id"] == "uksi/2001/544"


def _two_documents(tmp_path, monkeypatch):
    data = json.loads((tmp_path / "fca" / f"{SLUG}.json").read_text(encoding="utf-8"))
    data["document"]["slug"] = "fca-fg24-6"
    data["document"]["title"] = "Another paper"
    (tmp_path / "fca" / "fca-fg24-6.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("LEX_INDEX", "off")


def test_a_search_with_a_name_in_it_is_confined_and_says_so(held, monkeypatch):
    _two_documents(held, monkeypatch)
    wide = verbs.search(["safeguard funds"], mode="auto", source="guidance")
    assert {p["document_id"] for p in wide["provisions"]} == {SLUG, "fca-fg24-6"}
    for query in ("safeguard funds approach document", "safeguard funds FCA Approach Document"):
        answer = verbs.search([query], mode="auto", source="guidance")
        assert answer["status"] == "ok" and {p["document_id"] for p in answer["provisions"]} == {SLUG}, query
        assert answer["result"]["named_documents"] == [{"source": "guidance", "document_id": SLUG}]
        assert SLUG in answer["hint"] and "only that document was searched" in answer["hint"] and "take the name out" in answer["hint"]


def test_the_words_approach_and_document_apart_do_not_confine(held, monkeypatch):
    _two_documents(held, monkeypatch)
    for query in ("safeguard funds approach", "safeguard funds document", "approach to safeguard funds in a document"):
        answer = verbs.search([query], mode="auto", source="guidance")
        assert "named_documents" not in (answer["result"] or {}), query
