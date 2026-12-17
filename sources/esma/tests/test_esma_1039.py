"""ESMA75-453128700-1039 (market-abuse supervisory practices under MiCA), committed fixture.

New shapes: footnote references set as plain digits in the body's own type ("MEV 5 strategies"),
chapters 1-3 unnumbered while chapter 4's paragraphs are numbered from 1, a compliance chapter
with no number of its own, section numbers ending in a dot, and bold headings that wrap onto a
line the unnumbered text below must not be taken for.
"""

import copy
import dataclasses
import re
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
PDF = FIX / "ESMA75-453128700-1039.pdf"
DOC = DOCUMENTS["esma75-453128700-1039"]
SEQUENCE = FIX / "ESMA75-453128700-1039.poppler-sequence.txt"
WORDS = FIX / "ESMA75-453128700-1039.poppler-words.txt"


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


def test_a_footnote_reference_in_body_type_is_found_and_removed(built):
    data, body = built
    assert sorted(body.footnotes) == [1, 2, 3, 4, 5]
    text = paragraphs(data)["p1"]["text"]
    assert "MEV strategies" in text and "MEV 5" not in text
    assert {n: p for n, p, _ in body.positional_markers}[5] == 8


def test_without_the_declaration_the_same_pdf_fails_loudly():
    wrong = dataclasses.replace(DOC.layout, inline_footnote_markers=False)
    with pytest.raises(ValueError, match="footnote 5 has 0 body-side"):
        extract_body(PDF, wrong)


def test_a_number_that_opens_a_line_is_never_an_inline_marker():
    from common.narrative_pdf import _inline_marker

    class S:
        def __init__(self, text, x, y):
            self.text, self.x, self.y = text, x, y

        number = property(lambda self: int(self.text) if self.text.isdigit() else None)

    live = [S("word", 50, 100), S("5", 90, 100), S("5", 50, 80)]  # one mid-line, one opening a line
    assert [(s.x, s.y) for s in _inline_marker(live, 5, 1.0)] == [(90, 100)]
    assert _inline_marker([S("5", 50, 80)], 5, 1.0) == []


def test_unnumbered_chapters_keep_their_text_out_of_the_heading(built):
    data, _ = built
    purpose = next(a for a in data["articles"] if a["number"] == "3")
    assert purpose["title"] == "Purpose" and purpose["paragraphs"][0]["text"].startswith("These guidelines are based on")
    assert purpose["paragraphs"][0]["number"] == ""
    assert next(a for a in data["articles"] if a["number"] == "3.1")["title"] == "Status of the guidelines"


def test_numbering_starts_at_one_in_chapter_four_and_the_chapters_are_headings(built):
    data, _ = built
    h = data["extraction"]["headings"]
    assert "1. Scope" in h and "2. Legislative references, abbreviations, and definitions" in h
    assert "Compliance and reporting obligations" in h
    assert "4. Guidelines on supervisory practices for competent authorities to prevent and detect market abuse" in h
    assert "4.12. Third-country obstacles to the effective exercise of NCAs’ supervisory functions for the " \
           "detection of cross-border market abuse (Guideline 12)" in h
    first = next(a for a in data["articles"] if a["number"] == "4.1")
    assert first["paragraphs"][0]["number"] == "1"


def test_rows_and_declared_counts(built):
    data, body = built
    rows = [p["text"].split(" | ")[0] for a in data["articles"] for p in a["paragraphs"] if ".r" in p["id"]]
    assert rows == ["ESMA Regulation", "MiCA", "RTS on STOR", "CASP", "EC", "ESMA", "EU", "MEV", "PPAET",
                    "Social media", "Web-based platforms"]
    assert DOC.layout.table_row_counts == (3, 6, 2) and body.table_problems == []
    wrong = dataclasses.replace(DOC.layout, table_row_counts=(3, 5, 2))
    assert any("declares (3, 5, 2)" in p for p in extract_body(PDF, wrong).table_problems)


def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


# --- lettered lists and the several paragraphs of chapters 1-3 -------------------

def unnumbered(data, article_number):
    art = next(a for a in data["articles"] if a["number"] == article_number)
    return [p for p in art["paragraphs"] if not p["number"] and ".r" not in p["id"]]


def test_lettered_lists_are_points_of_their_paragraph(built):
    """a) b) c) are printed as separate blocks: seven paragraphs, 22 points (they used to be glued into the
    paragraph's text with no points)."""
    data, _ = built
    expected = {"20": "abc", "25": "abc", "27": "abc", "35": "abc", "37": "abc", "38": "ab", "39": "abcde"}
    for n, keys in expected.items():
        p = paragraphs(data)[f"p{n}"]
        assert [q["key"] for q in p["points"]] == list(keys), n
        assert [q["label"] for q in p["points"]] == [f"paragraph {n}({k})" for k in keys]
        assert not re.search(r"\ba\) ", p["text"]), n
    assert sum(len(p["points"]) for p in paragraphs(data).values()) == 22
    assert [n for n, p in ((p["number"], p) for p in paragraphs(data).values()) if p["points"]] == list(expected)


def test_each_source_paragraph_of_chapter_three_is_its_own_unit(built):
    """Chapters 3, 3.1 and 3.2 hold 2, 2 and 3 paragraphs; they used to be one unit each (one unit = one
    source block is now gated for every document that records block starts)."""
    data, body = built
    assert [len(unnumbered(data, a)) for a in ("3", "3.1", "3.2")] == [2, 2, 3]
    assert unnumbered(data, "3.2")[2]["text"].startswith("A template for notifications is available on ESMA’s website")
    labels = [p["label"] for a in ("3", "3.1", "3.2") for p in unnumbered(data, a)]
    assert len(labels) == len(set(labels)) and labels[0] == "section 3 (unnumbered paragraph 1)"
    assert DOC.layout.block_starts and DOC.layout.blank_line_blocks and DOC.scheme.closing_blocks
    assert body.exclusions["closing_blocks"] == len(body.block_starts) == 10  # recorded in the extraction block


def test_a_chapter_three_paragraph_merged_back_fails_the_gate(fresh):
    data, body = fresh
    art = next(a for a in data["articles"] if a["number"] == "3.2")
    first, second = [p for p in art["paragraphs"] if not p["number"] and ".r" not in p["id"]][:2]
    first["text"] += " " + second["text"]
    art["paragraphs"].remove(second)
    out = problems(data, body)
    assert any("runs across the start of a closing block" in p for p in out), out


def test_the_lifecycle_dates_follow_the_translations_not_the_cover_date():
    """Three months (application) and two months (reporting) run from publication in all languages; the
    translations date from 9 September 2025, so 9 December 2025 and 9 November 2025: labelled inferred."""
    assert (DOC.applies_from, DOC.compliance_deadline) == ("2025-12-09", "2025-11-09")
    assert DOC.dates_basis.startswith("inferred:") and "Last-Modified" in DOC.dates_basis
