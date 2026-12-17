"""ESMA75-223375936-6132 (systems and security access protocols under MiCA), committed fixture.

New against the earlier documents: the Word export writes the definitions table AFTER the text
that follows it on the page ("3 Purpose" comes first in the stream), so a row's place among the
body lines is read from the page and not from the order of the operands.
"""

import copy
import dataclasses
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from common.narrative_pdf import extract_body
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA75-223375936-6132.pdf"
DOC = DOCUMENTS["esma75-223375936-6132"]
SEQUENCE = FIX / "ESMA75-223375936-6132.poppler-sequence.txt"
WORDS = FIX / "ESMA75-223375936-6132.poppler-words.txt"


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


def test_the_definitions_table_sits_under_its_own_heading_not_under_purpose(built):
    """The rows come after "3 Purpose" in the content stream but above it on the page."""
    data, body = built
    definitions = next(a for a in data["articles"] if a["number"] == "2.3")
    assert [p["text"].split(" | ")[0] for p in definitions["paragraphs"]] == [
        "network and information system", "ICT risk", "ICT asset", "access control",
        "offerors and persons seeking admission to trading"]
    purpose = next(a for a in data["articles"] if a["number"] == "3")
    assert all(".r" not in p["id"] for p in purpose["paragraphs"]) and purpose["paragraphs"][0]["number"] == "4"
    assert [d["term"] for d in data["definitions"]][0] == "network and information system"
    assert DOC.layout.table_row_counts == (4, 5, 5) and body.table_problems == []


def test_unnumbered_sub_headings_under_a_guideline(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert titles.count("Administrative arrangements") == 1 and "Roles and responsibilities" in titles
    assert any(a["title"].startswith("Guideline 5: Cryptographic key management") for a in data["articles"])


def test_the_declared_row_counts_are_asserted():
    wrong = dataclasses.replace(DOC.layout, table_row_counts=(4, 5, 4))
    assert any("declares (4, 5, 4)" in p for p in extract_body(PDF, wrong).table_problems)


def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


# The definitions table is read column by column by poppler: that block is compared as a bag of
# the same words (exactly equal, in any order); every other word is compared in order.
TABLE = [("network and information", "these guidelines.", False)]


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)), set(), TABLE, [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


def test_paragraph_17_roman_points_i_to_vi_are_points(built):
    """The six roman points under paragraph 17 are points, not run into its text; the inline
    cross-reference "point ii." stays in the text of point iii."""
    data, body = built
    p17 = paragraphs(data)["p17"]
    assert p17["text"].endswith("arrangements to:") and problems(data, body) == []
    assert [(pt["key"], pt["label"]) for pt in p17["points"]] == [
        (k, f"paragraph 17({k})") for k in ("i", "ii", "iii", "iv", "v", "vi")]
    assert p17["points"][0]["text"].startswith("identify and assess the ICT risks")
    assert "point ii. and take action" in p17["points"][2]["text"]
    assert p17["points"][5]["text"].startswith("manage cryptographic keys")
