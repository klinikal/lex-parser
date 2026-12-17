"""ESMA75-453128700-1048 (Opinion to support the convergent application of MiCA: broker models).

An Opinion to national authorities (`doc_type: opinion`, `legal_weight: non_binding`): nine numbered
sections without a dot, 42 numbered paragraphs, points "a." "b." "c." in paragraph 13 and bullets in
paragraph 23, ten footnotes, one of which has words set at the body's own size (a quoted citation).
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
PDF = FIX / "ESMA75-453128700-1048.pdf"
DOC = DOCUMENTS["esma75-453128700-1048"]
SEQUENCE = FIX / "ESMA75-453128700-1048.poppler-sequence.txt"
WORDS = FIX / "ESMA75-453128700-1048.poppler-words.txt"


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


def test_points_and_bullets_are_cited_under_their_paragraph(built):
    data, _ = built
    p = paragraphs(data)
    assert [x["label"] for x in p["p13"]["points"]] == ["paragraph 13(a)", "paragraph 13(b)", "paragraph 13(c)"]
    assert [x["label"] for x in p["p23"]["points"]] == [f"paragraph 23 bullet {k}" for k in (1, 2, 3, 4)]
    assert "•" not in str(data["articles"])


def test_ten_footnotes_and_furniture_are_taken_out(built):
    _, body = built
    assert body.exclusions["footnote_markers"] == 10 == DOC.layout.footnote_count
    assert body.exclusions["header_lines"] == 3 and body.exclusions["page_number_lines"] == 7
    assert not any("MCIs are defined by the FSB" in ln for ln in body.lines)  # footnote 3, partly body-sized


def test_the_authors_spaced_dashes_are_declared(built):
    data, _ = built
    assert DOC.scheme.keep_spaced_dashes == ("decision - on", "order - to")
    assert "the very decision - on an ex-ante basis" in paragraphs(data)["p32"]["text"]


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


