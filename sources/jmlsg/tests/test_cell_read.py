"""JMLSG tables read cell by cell (`JmlsgLayout.cell_read_pages`): rows and cells are the PDF's own table tags, and every
character of every tagged cell is served once, in a row of its own table.

Independent source: the structure tree (rows) and pypdf's own text of the cells' marked content."""

import collections

import pypdf
import pytest

from common.pdf_ops import read_page, render
from common.pdf_tags import tagged_tables
from sources.jmlsg.documents import DOCUMENTS
from sources.jmlsg.tests.conftest import FIXTURES_DIR, _build

PDFS = {"jmlsg-part-2": "JMLSG-Part-II.pdf", "jmlsg-part-3": "JMLSG-Part-III.pdf"}
CASES = [(slug, page) for slug in PDFS for page in sorted(DOCUMENTS[slug].layout.cell_read_pages)]
_BUILT = {}


def _body(slug):
    if slug not in _BUILT:
        _BUILT[slug] = _build(slug, FIXTURES_DIR / PDFS[slug])
    return _BUILT[slug]


@pytest.mark.parametrize("slug,page", CASES)
def test_tagged_rows_are_served_and_every_cell_character_once(slug, page):
    body, _, _ = _body(slug)
    reader = pypdf.PdfReader(str(FIXTURES_DIR / PDFS[slug]))
    tables = [t for t in tagged_tables(reader) if page - 1 in t.pages]
    served = [ln for ln, pg in zip(body.lines, body.pages) if pg == page and " | " in ln]
    # one served row per tagged row that has text on the page (a row that runs on from the page before counts there too)
    page_obj = reader.pages[page - 1]
    inked = {s.mcid for s in read_page(page_obj) if s.mcid is not None and not s.blank}
    rows = [r for t in tables for r in t.rows if any(p == page - 1 and m in inked for c in r.cells for p, m in c.refs)]
    assert len(served) == len(rows), (slug, page, len(served), len(rows))
    # every character of the cells' text (pypdf's own reading of their marked content) is in the served rows, and no other
    mcids = {m for t in tables for r in t.rows for c in r.cells for p, m in c.refs if p == page - 1}
    keep = {s.ordinal for s in read_page(page_obj) if s.mcid in mcids}
    theirs = collections.Counter(c for c in render(page_obj, keep) if c.isalnum())
    mine = collections.Counter(c for ln in served for c in ln if c.isalnum())
    short, extra = theirs - mine, mine - theirs
    # letters exactly. A footnote's marker is a character of the cell's text ("requirements10") that the extractor takes
    # out and serves as the note's number, so a few digits are short, never extra.
    assert not [c for c in short if not c.isdigit()] and not extra, (short, extra)
    assert sum(short.values()) <= 6, short


def test_the_residual_risk_is_its_own_cell_in_part_2_8_5():
    # it used to land inside the mitigation sentence: "... will be performed on the third party. Low"
    _, data, _ = _body("jmlsg-part-2")
    text = next(p["text"] for a in data["articles"] for p in a["paragraphs"] if p["id"] == "p8.5")
    assert "performed on the third party. | Low Ability to pay in or withdraw cash" in text
    assert "third party. Low" not in text
