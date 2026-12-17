"""ESMA35-1872330276-2032 (transfer services for crypto-assets under MiCA), committed fixture.

Short (7 body pages). New against the earlier documents: rows of a tight abbreviations list in a
`geometry` table, where the tree's own row marks a boundary the spacing does not show, and a
definition row that runs onto the next page.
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
PDF = FIX / "ESMA35-1872330276-2032.pdf"
DOC = DOCUMENTS["esma35-1872330276-2032"]
SEQUENCE = FIX / "ESMA35-1872330276-2032.poppler-sequence.txt"
WORDS = FIX / "ESMA35-1872330276-2032.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def fires(found, *needles):
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_tight_abbreviation_rows_are_separated_by_the_trees_own_rows(built):
    """EC, ESFS, ESMA and EU are set one line under another: no space marks the rows, the tree does."""
    data, body = built
    rows = [p["text"] for a in data["articles"] for p in a["paragraphs"] if ".r" in p["id"]]
    assert [r.split(" | ")[0] for r in rows] == ["ESMA Regulation", "MiCA", "TOFR", "EC", "ESFS", "ESMA", "EU"]
    assert "EU | European Union" in rows and body.table_problems == []


def test_a_reference_row_that_runs_onto_the_next_page_is_one_row(built):
    data, _ = built
    tofr = next(p["text"] for a in data["articles"] for p in a["paragraphs"] if p["text"].startswith("TOFR"))
    assert tofr.endswith("amending Directive (EU) 2015/849") and tofr.count(" | ") == 1
    assert "information accompanying transfers of funds" in tofr


def test_points_roman_and_bullets(built):
    data, _ = built
    p = paragraphs(data)
    assert [x["label"] for x in p["p1"]["points"]] == ["paragraph 1(i)", "paragraph 1(ii)"]
    assert len(p["p12"]["points"]) == 16 and p["p12"]["points"][0]["label"] == "paragraph 12 bullet 1"


def test_the_declared_row_counts_are_asserted_by_the_extraction(built):
    import dataclasses

    from common.narrative_pdf import extract_body

    _, body = built
    assert DOC.layout.table_row_counts == (3, 4) and body.table_problems == []
    wrong = dataclasses.replace(DOC.layout, table_row_counts=(3, 3))  # as if two abbreviations were one row
    out = extract_body(PDF, wrong).table_problems
    assert any("rows per table are (3, 4), the layout declares (3, 3)" in p for p in out), out


def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


def vs_reference(data):
    tokens = [f"({t})" if t in ("i", "ii") else t for t in served_tokens(data)]
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(tokens), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window)


# --- paragraph 4 goes on in a second block (landing check, board 6386) -------------------------------

def test_the_psd2_sentence_after_paragraph_4_is_its_own_unit(built):
    """Paragraph 4 ends "... for crypto-asset transfers." and, after a blank line, "These guidelines apply without
    prejudice to the relevant rules under PSD 2 ..." starts a second block: an unnumbered paragraph of its own."""
    data, body = built
    assert DOC.layout.block_starts and DOC.layout.blank_line_blocks and DOC.scheme.closing_blocks
    assert body.exclusions["closing_blocks"] == len(body.block_starts) == 1
    p4 = paragraphs(data)["p4"]
    assert "without prejudice" not in p4["text"] and not p4["points"]
    second = [p for p in paragraphs(data).values() if p["text"].startswith("These guidelines apply without prejudice")]
    assert len(second) == 1 and not second[0]["number"] and second[0]["label"] == "section 3 (unnumbered paragraph 1)"
    assert second[0]["text"].endswith("notably EMTs.")
    labels = [p["label"] for a in data["articles"] for p in a["paragraphs"]]
    assert len(labels) == len(set(labels))


def test_the_second_block_merged_back_into_paragraph_4_fails_the_gate(fresh):
    data, body = fresh
    by = paragraphs(data)
    art = next(a for a in data["articles"] if any(p["id"] == "p4" for p in a["paragraphs"]))
    second = next(p for p in art["paragraphs"] if p["text"].startswith("These guidelines apply without prejudice"))
    by["p4"]["text"] += " " + second["text"]
    art["paragraphs"].remove(second)
    found = problems(data, body)
    assert any("closing block" in p or "block" in p for p in found), found
