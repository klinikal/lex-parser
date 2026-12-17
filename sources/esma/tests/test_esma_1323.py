"""ESMA75453128700-1323 (qualification of crypto-assets as financial instruments), committed fixture.

Second ESMA document, and the first whose structure tree tags tables by COLUMN: the rows
come from text positions (`tables="geometry"`). Expectations read off the PDF page by page.
"""

import copy
from pathlib import Path

import pytest

# Document verification tier (pytest.ini `documents`): this module re-verifies one already-verified document, so it
# runs with -m documents when the document is added or re-checked, not on every change.
pytestmark = pytest.mark.documents

from common.invariants import check_guidance_document
from sources.esma.documents import DOCUMENTS, resolve
from sources.esma.export import build

PDF = Path(__file__).parent / "fixtures" / "ESMA75453128700-1323.pdf"
DOC = DOCUMENTS["esma75453128700-1323"]
SEQUENCE = Path(__file__).parent / "fixtures" / "ESMA75453128700-1323.poppler-sequence.txt"
WORDS = Path(__file__).parent / "fixtures" / "ESMA75453128700-1323.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    data, body = build(PDF, DOC)
    return data, body


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body, doc=DOC):
    return check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs)


def fires(found, *needles):
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_registry_and_licence(built):
    data, _ = built
    assert resolve("ESMA75453128700-1323") is DOC and resolve("esma75453128700 1323") is DOC
    d = data["document"]
    assert (d["issuer"], d["reference"], d["published"] if "published" in d else d["lifecycle"]["published"]) == (
        "ESMA", "ESMA75453128700-1323", "2025-03-19")
    assert d["lifecycle"]["dates_basis"].startswith("inferred:") and d["licence"]["disclaimer"]
    assert d["lifecycle"]["applies_from"] == "2025-05-18"


def test_paragraphs_headings_and_the_tagged_page_furniture(built):
    data, body = built
    numbered = [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert numbered == [str(n) for n in range(1, 77)]
    h = data["extraction"]["headings"]
    assert h[:2] == ["1 Scope", "Who?"] and len(h) == 28  # 5 chapters, 8 sections, Who/What/When, 9 guidelines, 3 roman sub-headings
    assert "Crypto-assets which are unique and not fungible with other crypto-assets (NFTs) – Guideline 8" in h
    assert "i. Exclusion of instruments of payment" in h  # a heading, not a point of paragraph 15
    assert paragraphs(data)["p15"]["points"] == []
    # three pages carry the ESMA address line in the tagged footer besides the page number
    assert body.exclusions["header_lines"] == 3 == DOC.layout.furniture_lines


def test_footnotes_include_one_that_runs_over_a_page(built):
    _, body = built
    assert sorted(body.footnotes) == list(range(1, 40))
    assert body.footnotes[12].startswith("For more detail on the notion of instrument of payment")
    assert body.footnotes[12].endswith("Legal qualification of crypto-assets – survey to NCAs, p.11.")


def test_a_table_set_smaller_than_the_body_is_not_taken_for_footnotes(built):
    """The tables are 9pt, the footnotes 8pt, the body 11pt: the footnote size is the footnote
    text's, not the commonest size below the body."""
    _, body = built
    assert len(body.table_rows) == 23 and body.table_problems == []
    assert all(("OJ L" not in c) for r in body.table_rows for c in r.cells)


def test_rows_come_from_positions_one_unit_each(built):
    data, _ = built
    rows = lambda n: [p for a in data["articles"] if a["number"] == n for p in a["paragraphs"] if ".r" in p["id"]]
    assert [len(rows(n)) for n in ("2.1", "2.2", "2.3")] == [7, 13, 3]
    assert [r["text"] for r in rows("2.1")][:3] == [
        "AIFMD | Directive 2011/61/EU of the European Parliament and of the Council of 8 June 2011 on "
        "Alternative Investment Fund Managers and amending Directives 2003/41/EC and 2009/65/EC and "
        "Regulations (EC) No 1060/2009 and (EU) No 1095/2010.",
        "DLTR | Regulation (EU) 2022/858 of the European Parliament and of the Council of 30 May 2022 on a "
        "pilot regime for market infrastructures based on distributed ledger technology.",
        "ESMA Regulation | Regulation (EU) No 1095/2010 of the European Parliament and of the Council of "
        "24 November 2010 establishing a European Supervisory Authority (European Securities and Markets "
        "Authority), amending Decision No 716/2009/EC and repealing Commission Decision 2009/77/EC.",
    ]
    # the abbreviations table continues on the next page; the row after the break is the next row
    assert [r["text"] for r in rows("2.2")][5:7] == ["EMT | Electronic money token", "ESMA | European Securities and Markets Authority"]
    assert [d["term"] for d in data["definitions"]] == ["DLT", "NFT", "Hybrid tokens"]


def test_a_cross_reference_range_is_not_split_by_a_stray_space(built):
    data, _ = built
    assert "points (4)-(10) of MiFID II" in paragraphs(data)["p45"]["text"] + paragraphs(data)["p47"]["text"]
    assert not any(" -(" in p["text"] for p in paragraphs(data).values())
    assert not any(" ”" in p["text"] for p in paragraphs(data).values())


def test_guidelines_are_headings_so_their_paragraphs_sit_under_them(built):
    data, _ = built
    art = next(a for a in data["articles"] if "Guideline 8" in a["title"])
    assert [p["number"] for p in art["paragraphs"]] == [str(n) for n in range(65, 74)]


# --- mutations, each pinned to the check that must catch it -------------------------------------


def built_copy():
    data, body = build(PDF, DOC)
    return data, body


class _Show:  # the few fields _rows_from_positions reads
    def __init__(self, ordinal, x, y, size=9.0, blank=False):
        self.ordinal, self.x, self.y, self.size, self.blank = ordinal, x, y, size, blank


TYPOGRAPHY = (11.0, 8.0, 14.0)  # body size, footnote size, body line pitch


def _geo():
    return {"ncols": {0: 2}, "kinds": {0: ["TD", "TD"]}, "count": {}, "last": {}}


def test_rows_that_do_not_start_on_one_baseline_are_reported():
    """Two columns whose first lines are not level are not a row."""
    from common import narrative_pdf

    in_cell = {(0, 0, 0): [_Show(1, 70.0, 600.0)], (0, 0, 1): [_Show(2, 200.0, 560.0)]}  # 40pt apart
    _, _, out = narrative_pdf._rows_from_positions(5, in_cell, set(), TYPOGRAPHY, {}, _geo())
    assert any("do not all start on one baseline" in p for p in out)


def test_a_cluster_with_no_first_column_at_the_top_of_a_page_continues_the_row_before():
    from common import narrative_pdf

    geo, accs = _geo(), {}
    page4 = {(0, 0, 0): [_Show(1, 70.0, 200.0)], (0, 0, 1): [_Show(2, 200.0, 200.0)]}
    _, acc_of, problems = narrative_pdf._rows_from_positions(4, page4, set(), TYPOGRAPHY, accs, geo)
    first = acc_of[(0, 0)]
    page5 = {(0, 0, 1): [_Show(1, 200.0, 700.0)]}  # the description carries on; nothing in column one
    _, acc_of, problems5 = narrative_pdf._rows_from_positions(5, page5, set(), TYPOGRAPHY, accs, geo)
    assert acc_of[(0, 0)] is first and geo["count"][0] == 1 and problems == [] and problems5 == []
    page5b = {(0, 0, 0): [_Show(1, 70.0, 700.0)], (0, 0, 1): [_Show(2, 200.0, 700.0)]}  # a new term: a new row
    _, acc_of, _ = narrative_pdf._rows_from_positions(6, page5b, set(), TYPOGRAPHY, accs, geo)
    assert acc_of[(0, 0)] is not first and geo["count"][0] == 2


def test_the_declared_row_counts_match_the_pdf(built):
    _, body = built
    assert DOC.layout.table_row_counts == (7, 13, 3)
    assert body.table_problems == []


def test_two_rows_merged_by_the_gap_rule_fail_the_declared_count():
    """Rows one blank line apart merge if the gap rule is loosened: the declared count notices."""
    import dataclasses

    from common.narrative_pdf import extract_body

    loose = dataclasses.replace(DOC.layout, row_gap_lines=3.0)
    body = extract_body(PDF, loose)
    assert any("rows per table are" in p and "declares (7, 13, 3)" in p for p in body.table_problems), \
        body.table_problems
    data, _ = build(PDF, DOC)
    out = check_guidance_document(body, data, DOC.scheme, loose, DOC.numbered_paragraphs)
    assert any(p.startswith("table:") and "rows per table" in p for p in out)


# --- the in-order comparison against a committed poppler reading, and a vocabulary check ----------------------------------------------


