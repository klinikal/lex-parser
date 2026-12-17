"""ESMA75-453128700-1263 (Supervisory Briefing: Authorisation of CASPs under MiCA, 31 January 2025), committed fixture.

Chapters 1-8, sections 3.1-8.2, dash and circle bullets and prose with no numbered paragraphs.
Footnote 12 is cited in the body ("holdings12") and
its text is not printed anywhere in the PDF: the layout declares it (`unprinted_footnotes`).
"""

import dataclasses
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA75-453128700-1263.pdf"
DOC = DOCUMENTS["esma75-453128700-1263"]
SEQUENCE = FIX / "ESMA75-453128700-1263.poppler-sequence.txt"
WORDS = FIX / "ESMA75-453128700-1263.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


def test_summary_and_list_items_are_separate_blocks_even_at_a_page_break(built):
    data, _ = built
    by_section = {a["number"]: a["paragraphs"] for a in data["articles"]}
    assert [p["text"].split()[0] for p in by_section["1"]] == ["Contents", "ESMA", "The", "The"]
    autonomy = by_section["4.2"]
    assert len(autonomy) == 22
    assert autonomy[0]["text"].endswith("the proportionality principle.")
    assert autonomy[1]["text"].startswith("- The CASP should have")
    assert autonomy[-3]["text"].endswith("lies outside the EU.")
    assert autonomy[-2]["text"].startswith("o The EU-entity representatives")
    assert autonomy[-1]["text"].startswith("o The EU-entity executive management board")


def test_footnote_12_is_declared_as_never_printed(built):
    _, body = built
    assert DOC.layout.unprinted_footnotes == (12,) and body.footnotes[12] == "" and len(body.footnotes) == 13
    wrong = dataclasses.replace(DOC.layout, unprinted_footnotes=())
    with pytest.raises(ValueError, match="footnote 12 has 1 body-side"):
        build(PDF, dataclasses.replace(DOC, layout=wrong))


def vs_reference(data):
    glyphs = set(DOC.layout.glyph_bullets)
    ref = [t for t in SEQUENCE.read_text(encoding="utf-8").split() if t not in glyphs]
    return unexplained(ref, [t for t in served_tokens(data) if t not in glyphs], set(), [], [])


def test_wrapped_section_titles_are_whole_and_the_contents_page_agrees(built):
    """BLOCKING bar: top-level titles. A section title that wraps keeps its second line (the contents lists it whole),
    chapter 7's unnumbered sub-heading is a section of its own, and the contents check passes with one declared
    variant: the contents page prints 6.4 as a long sentence that the body heading shortens."""
    from common.narrative_pdf import extract_body
    from common.sections import check_document_sections

    data, body = built
    titles = {a["number"]: a["title"] for a in data["articles"]}
    assert titles["5.2"].endswith("service providers (article 73(1)(a)") and titles["5.2"].startswith("Ensuring outsourcing")
    assert titles["5.3"].endswith("supervisory functions of competent authorities")
    assert titles["6.2"].endswith("supervisory board members")
    assert titles["6.3"].endswith("executive management board members")
    assert titles["8.1"].endswith("the NCAs\u2019 websites")
    assert [a["title"] for a in data["articles"] if a["number"] == ""] == ["Core principles/minimum standards"]
    variants = {"experience in the regulated fina nce industry. F&P assessment where criminal proceedings are on-going":
                "F&P assessment where criminal proceedings are on-going"}
    res = check_document_sections(PDF, extract_body(PDF, DOC.layout), DOC.scheme, DOC.layout.first_page, DOC.layout.last_page, variants)
    assert res.problems == [] and res.source == "contents"


def test_chapters_that_open_with_a_sub_section_are_units_with_no_paragraph_of_their_own(built):
    data, _ = built
    numbers = [a["number"] for a in data["articles"]]
    assert numbers[:5] == ["1", "2", "3", "3.1", "3.2"] and numbers[-3:] == ["8", "8.1", "8.2"] and "" in numbers
    titles = {a["number"]: a["title"] for a in data["articles"]}
    assert titles["1"] == "Executive Summary" and titles["4.3"] == "Internal control function"
    # the six chapters that open with a sub-section hold no paragraph of their own; each is still a unit (title_unit_levels)
    assert [a["number"] for a in data["articles"] if not a["paragraphs"]] == ["3", "4", "5", "6", "7", "8"]
