"""ESMA75-113276571-1742 (Opinion on services in relation to non-MiCA-compliant ARTs and EMTs).

The first ESMA document that is not a guideline: an Opinion to national authorities, so its
`doc_type` is "opinion" and its legal weight "non_binding" (no comply-or-explain notification).
Shapes new against the guidelines: the date and reference sit ABOVE the title and are furniture,
the title is four lines, and a hyphen at a line end before a capital ("non -" / "MiCA") is one word.
"""

import copy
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
PDF = FIX / "ESMA75-113276571-1742.pdf"
DOC = DOCUMENTS["esma75-113276571-1742"]
SEQUENCE = FIX / "ESMA75-113276571-1742.poppler-sequence.txt"
WORDS = FIX / "ESMA75-113276571-1742.poppler-words.txt"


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


def test_date_reference_and_address_are_furniture_the_title_is_not_served(built):
    _, body = built
    assert body.exclusions["header_lines"] == 3 == DOC.layout.furniture_lines
    assert body.exclusions["footnote_markers"] == 1 and body.exclusions["page_number_lines"] == 5
    assert not any("8 October 2026" in ln or "ESMA75-113276571-1742" in ln for ln in body.lines)


def test_a_hyphen_at_a_line_end_before_a_capital_is_one_word(built):
    data, _ = built
    text = paragraphs(data)["p22"]["text"]
    assert "non-MiCA compliant ARTs or EMTs" in text and "non - MiCA" not in text


def test_three_bold_lines_inside_paragraphs_are_prose_not_headings(built):
    data, _ = built
    assert "ESMA considers that CASPs should not provide crypto-asset services in relation to ARTs or EMTs that are not compliant" in paragraphs(data)["p12"]["text"]
    assert "trading platform, provides exchange services" in paragraphs(data)["p21"]["text"]


# --- the independent comparisons, no poppler needed --------------------------------------------

def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return out


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


