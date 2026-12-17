"""ESMA35-43-3172 (Guidelines on certain aspects of the MiFID II suitability requirements, 3 April 2023).

Roman chapters "I." to "V.", sections "I.I" to "I.IV" in capitals (the first wraps), twelve "General
guideline N" and twelve "Supporting guidelines" headings, 112 numbered paragraphs, 37 footnotes, a
legislative-references table and a definitions table (4 rows each, set with no space between them).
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
PDF = FIX / "ESMA35-43-3172.pdf"
DOC = DOCUMENTS["esma35-43-3172"]
SEQUENCE = FIX / "ESMA35-43-3172.poppler-sequence.txt"
WORDS = FIX / "ESMA35-43-3172.poppler-words.txt"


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


def test_chapters_sections_and_the_twelve_general_guidelines(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert titles.count("Supporting guidelines") == 12
    assert [t for t in titles if t.startswith("General guideline")] == [f"General guideline {n}" for n in range(1, 13)]
    assert any(t.startswith("INFORMATION TO CLIENTS ABOUT THE PURPOSE OF THE SUITABILITY ASSESSMENT") for t in titles)


def test_two_tables_of_four_rows_declared_per_table(built):
    _, body = built
    assert DOC.layout.table_rows_gapless == (0, 1) and DOC.layout.table_row_counts == (4, 4)
    assert body.table_problems == []


def test_the_authors_dashes_and_the_prose_lines_are_declared_and_gated(built):
    data, body = built
    assert len(DOC.scheme.keep_spaced_dashes) == 6
    fewer = dataclasses.replace(DOC.scheme, keep_spaced_dashes=DOC.scheme.keep_spaced_dashes[:-1])
    assert any("spaced dashes in the body differ" in p
               for p in check_guidance_document(body, data, fewer, DOC.layout, DOC.numbered_paragraphs))
    more = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose + (DOC.scheme.emphasised_prose[0],))
    assert any("emphasised prose lines differ" in p and "declared but not found" in p
               for p in check_guidance_document(body, data, more, DOC.layout, DOC.numbered_paragraphs))
    undeclared = dataclasses.replace(DOC.scheme, emphasised_prose=DOC.scheme.emphasised_prose[:-1])
    assert check_guidance_document(body, data, undeclared, DOC.layout, DOC.numbered_paragraphs)  # read as a heading


def test_the_moved_number_window_is_measured(built):
    data, _ = built
    assert DOC.layout.moved_number_window == 170
    tokens = wrapped_joined(served_tokens(bracketed(data)))
    reference = SEQUENCE.read_text(encoding="utf-8").split()
    assert unexplained(reference, tokens, set(), TABLE, [], moved_numbers=True, moved_window=170) == []
    assert unexplained(reference, tokens, set(), TABLE, [], moved_numbers=True, moved_window=100)


# --- the independent comparisons, no poppler needed --------------------------------------------

def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return out


# The legislative-references table is read column by column by poppler: compared as an exact bag.
TABLE = [("ESMA Regulation", "operating conditions for investment firms.", False)]


# These four lists print "(a)", the one under paragraph 1 prints "a."; served keys carry no brackets.
PAREN_LISTS = ("p53", "p66", "p108", "p109")


def bracketed(data):
    import copy as _copy
    out = _copy.deepcopy(data)
    for art in out["articles"]:
        for p in art["paragraphs"]:
            if p["id"] in PAREN_LISTS:
                for q in p["points"]:
                    q["key"] = f"({q['key']})"
    return out


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(bracketed(data))), set(), TABLE, [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


# --- a paragraph or point that continues in a second block ------------------

def unnumbered_of(data, title):
    art = next(a for a in data["articles"] if a["title"] == title and a["paragraphs"])
    return [p for p in art["paragraphs"] if not p["number"] and ".r" not in p["id"]]


def test_a_second_block_after_a_blank_line_is_its_own_unit(built):
    """The re-scan found five units that held two source blocks: a point and four paragraphs whose text goes
    on in a block after a blank line. Each continuation is now an unnumbered paragraph of its own."""
    data, body = built
    assert DOC.layout.block_starts and DOC.layout.blank_line_blocks and DOC.scheme.closing_blocks
    assert body.exclusions["closing_blocks"] == len(body.block_starts) == 8
    texts = [p["text"] for a in data["articles"] for p in a["paragraphs"] if not p["number"] and ".r" not in p["id"]]
    for start in ("Throughout the process, firms should adopt a neutral", "An evaluation could then be initiated",
                  "When providing investment advice with a portfolio approach", "When a firm conducts a suitability assessment based on",
                  "Firms should be especially prudent regarding credit risk"):
        assert any(t.startswith(start) for t in texts), start
    labels = [p["label"] for a in data["articles"] for p in a["paragraphs"]]
    assert len(labels) == len(set(labels))


def test_a_continuation_block_merged_back_fails_the_gate(fresh):
    data, body = fresh
    art = next(a for a in data["articles"] if any(p["text"].startswith("Firms should be especially prudent regarding credit risk")
                                                  for p in a["paragraphs"]))
    idx = next(i for i, p in enumerate(art["paragraphs"]) if p["text"].startswith("Firms should be especially prudent"))
    art["paragraphs"][idx - 1]["text"] += " " + art["paragraphs"][idx]["text"]
    del art["paragraphs"][idx]
    out = problems(data, body)
    assert any("runs across the start of a closing block" in p for p in out), out


def test_bracketed_lists_are_points_and_a_wrapped_cross_reference_is_not(built):
    """(a)-(b) under 53 and 66, (a)-(b) under 108, (a)-(d) under 109 print "(a)" at the line start;
    "points (a) to (c) of Article 2(7)" wraps so that "(c) of Article 2(7)" opens a line and stays prose."""
    data, body = built
    by = {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}
    assert {n: [q["key"] for q in by[n]["points"]] for n in PAREN_LISTS} == {
        "p53": ["a", "b"], "p66": ["a", "b"], "p108": ["a", "b"], "p109": ["a", "b", "c", "d"]}
    assert [q["label"] for q in by["p109"]["points"]][3] == "paragraph 109(d)"
    assert by["p109"]["points"][0]["text"].startswith("maintain adequate recording")
    assert "(c) of Article 2(7)" in " ".join(q["text"] for a in data["articles"] for q in a["paragraphs"])
    assert check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs) == []
