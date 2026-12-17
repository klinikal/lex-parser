"""EBA/GL/2024/01 (guidelines amending the ML/TF risk factors guidelines) against the real PDF.

An AMENDING document: its paragraphs are instructions that quote the text they
insert or replace. New for the loop: quoted text with its own lists and
numbering (not this document's structure), words broken at the end of a line
with a hyphen throughout, and a quotation the source itself leaves unclosed.
"""

from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative import HeadingRule, NumberingScheme, UnmappedText, split
from common.narrative_pdf import NarrativeBody, dehyphenate
from sources.eba.documents import DOCUMENTS
from sources.eba.export import build

FIXTURE = Path(__file__).parent / "fixtures" / "EBA-GL-2024-01.pdf"
DOC = DOCUMENTS["eba-gl-2024-01"]


@pytest.fixture(scope="module")
def built():
    return build(FIXTURE, DOC)


@pytest.fixture(scope="module")
def paras(built):
    return {p["number"]: p for a in built[0]["articles"] for p in a["paragraphs"] if p["number"]}


def test_it_amends_the_risk_factors_guidelines_and_is_never_merged_into_them(built):
    life = built[0]["document"]["lifecycle"]
    assert life["amends"] == ["EBA/GL/2021/02"] and life["superseded_by"] == [] and life["status"] == "in_force"
    assert (life["published"], life["applies_from"], life["compliance_deadline"]) == (
        "2024-01-16", "2024-12-30", "2024-08-28")


def test_quoted_text_stays_inside_the_paragraph_that_quotes_it(built, paras):
    p35 = paras["35"]
    assert p35["text"] == "The following Guideline 21 is inserted:"
    # "(xii) ‘Guideline 21: ..." is a heading of its own (the PDF prints it after paragraph 35, and the quotation opens in
    # it): the inserted guideline is the one unnumbered paragraph of that part, its lists not this document's points
    part = next(a for a in built[0]["articles"] if a["title"].startswith("‘Guideline 21: Sectoral Guideline"))
    assert part["number"] == "xii" and len(part["paragraphs"]) == 1 and part["paragraphs"][0]["number"] == ""
    assert "21.16. Where the information on customers and transactions" in part["paragraphs"][0]["text"]
    assert part["paragraphs"][0]["points"] == [] and p35["points"] == []
    p10 = paras["10"]
    assert "d) Where the firm is launching new products" in p10["text"] and p10["points"] == []


def test_words_broken_at_a_line_end_are_joined_and_compounds_keep_their_hyphen(built, paras):
    text = " ".join(p["text"] for a in built[0]["articles"] for p in a["paragraphs"])
    assert "the information the customer has provided" in text and "cus- tomer" not in text
    assert "crypto-assets" in text and "cryptoassets" not in text
    assert "micro-payments" in text and "financial institutions should consider" in text
    assert "undertaking(s)" in text and "appropriateness/knowledge" in text
    assert "add resses" not in text and "addresses," in text


def test_dehyphenate_decides_by_the_documents_own_spelling_and_reports_what_it_cannot():
    lines = ["the customer should check", "the cus-", "tomer and the crypto-", "assets of the customer.",
             "A crypto-assets note and an other thing", "the ade-", "quate item"]
    out, unresolved, applied, auto = dehyphenate(lines, frozenset())
    joined = " ".join(out)
    assert "the customer and the crypto-assets of the customer." in joined  # drop one, keep one
    assert unresolved == ["ade- quate"] and "ade-" in joined  # never seen elsewhere: left for review
    out, unresolved, applied, auto = dehyphenate(lines, frozenset({"ade-~quate"}))
    assert unresolved == [] and "the adequate item" in " ".join(out) and applied == [("ade- quate", "adequate")]


def test_a_quotation_must_close_unless_the_scheme_declares_the_sources_missing_mark():
    scheme = NumberingScheme(
        noun="paragraph", quotes=True,
        headings=(HeadingRule(1, r"(?P<number>\d)\.\s+(?P<title>[A-Z].*)", lines=1),),
    )
    closed = NarrativeBody(lines=["1. Amend", "1. The text is replaced:", "‘a) New text", "b) more.’", "2. Next one"],
                           exclusions={}, word_repairs=[])
    assert [p.number for a in split(closed, scheme).articles for p in a.paragraphs] == ["1", "2"]
    unclosed = NarrativeBody(lines=["1. Amend", "1. The text is replaced:", "‘a) New text", "b) more", "2. Next one"],
                             exclusions={}, word_repairs=[])
    with pytest.raises(UnmappedText, match="never closed"):
        split(unclosed, scheme)
    from dataclasses import replace
    allowed = split(unclosed, replace(scheme, quote_may_run_to_end=True))
    assert [p.number for a in allowed.articles for p in a.paragraphs] == ["1"]  # the open quote swallows the rest


# --- mutations that must fail ---

import copy  # noqa: E402


def _gate(built, mutate, pinned=True):
    data, body = built
    data = copy.deepcopy(data)
    mutate(data)
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs if pinned else None)


def test_a_real_marker_glued_into_a_quoting_nodes_lead_in_is_caught(built):
    def plant(d):
        p = next(p for a in d["articles"] for p in a["paragraphs"] if p["number"] == "35")
        assert p["text"].startswith("The following Guideline 21 is inserted:")
        p["text"] = p["text"].replace("is inserted:", "is inserted: 36. a merged paragraph", 1)

    assert any("marker-shaped token '36.'" in x for x in _gate(built, plant))


def test_a_marker_inside_the_quoted_part_is_not_this_documents_boundary_but_altered_quotes_are_caught(built):
    def inside(d):
        p = next(p for a in d["articles"] for p in a["paragraphs"] if p["number"] == "10")
        p["text"] = p["text"].replace("d) Where the firm", "d) 36. Where the firm", 1)

    problems = _gate(built, inside)
    assert not any("marker-shaped" in x for x in problems)  # quoted: not judged as a boundary
    assert any("text not found" in x or "invented" in x for x in problems)  # but the text changed: caught


def test_an_unclosed_quotation_is_allowed_only_in_the_final_paragraph():
    scheme = NumberingScheme(
        noun="paragraph", quotes=True, quote_may_run_to_end=True,
        headings=(HeadingRule(1, r"(?P<number>\d)\.\s+(?P<title>[A-Z].*)", lines=1),),
    )
    ok = NarrativeBody(lines=["1. Amend", "1. First.", "2. Last, quoting:", "‘a) text never closed"],
                       exclusions={}, word_repairs=[])
    assert split(ok, scheme).unclosed_quote
    middle = NarrativeBody(lines=["1. Amend", "1. First, quoting:", "‘a) text never closed", "2. Last."],
                           exclusions={}, word_repairs=[])
    # the open quote swallows paragraph 2, so it ends in paragraph 1: that is the final paragraph here,
    # which is exactly why the count must be pinned: a real "2." was lost
    narrative = split(middle, scheme)
    assert [p.number for a in narrative.articles for p in a.paragraphs] == ["1"]


def test_an_unclosed_quotation_needs_a_pinned_paragraph_count(built):
    data, body = built
    assert check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs) == []
    unpinned = check_guidance_document(body, data, DOC.scheme, DOC.layout)
    assert any("unclosed" in x and "pinned" in x for x in unpinned)


def test_every_wrapped_hyphen_the_document_decided_is_recorded_not_only_the_unresolved(built):
    data, body = built
    joins = {tuple(j[:2]): j[2] for j in data["extraction"]["wrapped_hyphens"]}
    assert joins[("cus- tomer", "customer")] == "dropped"
    assert any(kind == "kept" and result.startswith("crypto-") for (_, result), kind in joins.items())

    def tamper(d):
        d["extraction"]["wrapped_hyphens"] = d["extraction"]["wrapped_hyphens"][1:]

    assert any("wrapped-hyphen joins differ" in x for x in _gate(built, tamper))
