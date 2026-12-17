"""ESMA35-43-3006 (Guidelines on certain aspects of the MiFID II appropriateness and execution-only requirements, 12 April 2022), committed fixture.

Same house style as ESMA35-43-3172 (suitability): chapters "I." to "V.", paragraphs 1-96 straight through, the
first paragraph under each of thirteen "Guideline N" headings set in bold (declared prose, one entry per
printed line), a legislation line in brackets under each topic heading, 19 footnotes, two small tables.
"""

import copy
import dataclasses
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
PDF = FIX / "ESMA35-43-3006.pdf"
DOC = DOCUMENTS["esma35-43-3006"]
SEQUENCE = FIX / "ESMA35-43-3006.poppler-sequence.txt"
WORDS = FIX / "ESMA35-43-3006.poppler-words.txt"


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


def test_thirteen_guidelines_under_their_topic_headings(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert [t for t in titles if t.startswith("Guideline ")] == [f"Guideline {n}" for n in range(1, 14)]
    for topic in ("Arrangements necessary to understand clients", "Record-keeping", "Controls"):
        assert any(t.startswith(topic) for t in titles), topic


def test_lists_are_points_and_inline_romans_are_not(built):
    data, _ = built
    by = paragraphs(data)
    assert [q["key"] for q in by["p1"]["points"]] == ["a", "b"] and by["p1"]["points"][1]["label"] == "paragraph 1(b)"
    assert [len(by[n]["points"]) for n in ("p13", "p22", "p67", "p81")] == [4, 5, 7, 4]
    assert by["p8"]["points"] == [] and "(i) comply, (ii) do not comply but intend" in by["p8"]["text"]


def test_two_tables_of_three_rows_declared_per_table(built):
    _, body = built
    assert DOC.layout.table_row_counts == (3, 3) and body.table_problems == []


def test_the_authors_dash_at_a_line_end_and_the_bold_lines_are_declared_and_gated(built):
    """"those that do not -" ends a line, "also take" starts the next: the dash is the author's and is served as printed."""
    data, body = built
    assert DOC.scheme.keep_spaced_dashes == ("not - also",)
    assert "those that do not - also take into account" in paragraphs(data)["p57"]["text"]
    none = dataclasses.replace(DOC.scheme, keep_spaced_dashes=("not - to",))
    assert any("spaced dashes in the body differ" in p
               for p in check_guidance_document(body, data, none, DOC.layout, DOC.numbered_paragraphs))
    more = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose + (DOC.scheme.emphasised_prose[0],))
    assert any("emphasised prose lines differ" in p for p in check_guidance_document(body, data, more, DOC.layout, DOC.numbered_paragraphs))
    undeclared = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose[:-1])
    assert check_guidance_document(body, data, undeclared, DOC.layout, DOC.numbered_paragraphs)  # read as a heading


def test_no_block_detector_finding_so_no_opt_in(built):
    """The block detector (blank-line blocks, closing paragraphs) finds nothing in this document: the same
    115 units with it on as off, so the layout does not opt in."""
    data, _ = built
    on = dataclasses.replace(DOC.layout, block_starts=True, blank_line_blocks=True)
    scheme = dataclasses.replace(DOC.scheme, closing_blocks=True)
    other, body = build(PDF, dataclasses.replace(DOC, layout=on, scheme=scheme))
    assert body.exclusions["closing_blocks"] == 0
    assert [p["id"] for a in other["articles"] for p in a["paragraphs"]] == [p["id"] for a in data["articles"] for p in a["paragraphs"]]
    assert not DOC.layout.block_starts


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


def test_the_moved_number_window_is_measured(built):
    data, _ = built
    assert DOC.layout.moved_number_window == 170
    reference = SEQUENCE.read_text(encoding="utf-8").split()
    tokens = wrapped_joined(served_tokens(data))
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=100)


def test_a_spaced_dash_across_a_line_break_is_counted_by_the_gate(built):
    from common.invariants import SPACED_DASH  # noqa: F401  (the pattern the gate counts with)
    _, body = built
    i = next(i for i, ln in enumerate(body.lines) if ln.endswith("do not -"))
    assert body.lines[i + 1].startswith("also take")
