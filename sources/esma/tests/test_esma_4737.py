"""ESMA65-294529287-4737 (revised guidelines on outsourcing to cloud service providers, 30 September 2025), committed fixture.

Chapters 1-5 (no dot), sections 2.1-4.2, nine "Guideline N." headings, paragraphs 1-48, "a)" points with "i." sub-points
under 20(a), 13 footnotes. Abbreviations are read by row. The references and definitions are read as lines:
the PDF's table tags cut a row that runs over a page into a second table, so they are not used; poppler reads those columns in another
order, which the ordered comparison declares as two bag windows. Every word is present and in order (the committed
comparison); paragraph and point placement inside a section is best effort.
"""

import copy
import re
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA65-294529287-4737.pdf"
DOC = DOCUMENTS["esma65-294529287-4737"]
SEQUENCE = FIX / "ESMA65-294529287-4737.poppler-sequence.txt"
WORDS = FIX / "ESMA65-294529287-4737.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_the_sections_are_the_printed_ones(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert [re.match(r"Guideline \d+", t).group() for t in titles if t.startswith("Guideline ")] == [f"Guideline {n}" for n in range(1, 10)]
    for t in ("Legislative references", "Abbreviations", "Definitions", "Purpose", "Status of the guidelines", "Reporting requirements"):
        assert t in titles, t


def test_the_2_3_heading_is_read_although_its_bold_face_is_lost(built):
    """"2.3 Definitions" is set in the regular face at 14pt: a line set clearly larger than the body counts as a heading line."""
    _, body = built
    assert "2.3 Definitions" in body.lines and "2.3 Definitions" in body.emphasis_lines


def test_the_abbreviations_are_separate_rows(built):
    data, _ = built
    rows = next(a["paragraphs"] for a in data["articles"] if a["number"] == "2.2")
    assert [p["text"] for p in rows] == [
        "CSP | Cloud service provider",
        "ESMA | European Securities and Markets Authority",
        "EU | European Union",
    ]


def test_lists_and_nested_roman_points(built):
    data, _ = built
    by = paragraphs(data)
    assert [q["key"] for q in by["p16"]["points"]] == list("abcdefghijklm")
    assert [len(q["sub_points"]) for q in by["p20"]["points"]] == [7, 0]
    assert by["p20"]["points"][0]["sub_points"][6]["label"] == "paragraph 20(a)(vii)"


def test_the_firms_definition_list_is_declared_prose_not_a_point_of_the_row_above(built):
    assert DOC.scheme.prose_line_starts == ("a) depositaries referred to", "b) depositaries referred to")


def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return out


# poppler reads these tables column by column: each block is compared as a bag of the same words
TABLES = list(DOC.poppler_table_blocks)


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)), set(), TABLES, [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


