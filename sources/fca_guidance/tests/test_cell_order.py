"""Tables read cell by cell (`FcaLayout.cell_order_pages`): a cell that wraps keeps its sentence, rows come in printed order.

Independent sources: the PDF's own table tags (rows and cells, `common/pdf_tags.py`) and pdftotext's words for the page."""

import collections
import re
import subprocess

import pypdf
import pytest

from common.pdf_tags import tagged_tables
from sources.fca_guidance.documents import DOCUMENTS
from sources.fca_guidance.tests.conftest import built, fixture_pdf

SLUGS = sorted(s for s, d in DOCUMENTS.items() if d.layout.cell_order_pages)
# a figure the PDF does not tag as a table (a diagram of three boxes in columns): rows are read from the page, not the tags
UNTAGGED = {("fca-ps23-6", 12)}
# the tags cut a label that spans several rows into rows of their own (CP26/37 Table 1: "Certification and the Directory" over
# four sub-rows); the page is read as the three printed rows, each right-hand cell whole
ROWSPAN = {("fca-cp26-37", 5)}


def _pages(slug):
    return [(slug, p) for p in DOCUMENTS[slug].layout.cell_order_pages]


@pytest.mark.parametrize("slug,page", [c for s in SLUGS for c in _pages(s)])
def test_the_rows_and_cells_are_the_pdfs_own_tags_and_no_word_is_lost_or_added(slug, page):
    body, _, doc = built(slug)
    served = [ln for ln, pg in zip(body.lines, body.pages) if pg == page and "|" in ln]
    reader = pypdf.PdfReader(str(fixture_pdf(slug)))
    tagged = [len(r.cells) for t in tagged_tables(reader) for r in t.rows
              if (pgs := [p for c in r.cells for p, _ in c.refs]) and min(pgs) + 1 == page]
    if (slug, page) in UNTAGGED:
        assert tagged == [] and len(served) >= 2
    elif (slug, page) in ROWSPAN:
        assert len(served) == 3 and len(tagged) == 8
    else:
        assert _shape_ok([row.count("|") + 1 for row in served], tagged), (slug, page, [r[:60] for r in served], tagged)
    # every letter and digit of the page is served once: pdftotext's less the page's furniture, against the served lines
    # (letters, not words: a wrapped hyphen or a declared kerning repair joins words)
    text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(fixture_pdf(slug)), "-"],
                          capture_output=True, text=True, check=True).stdout
    theirs = collections.Counter(c for c in text if c.isalnum())
    mine = collections.Counter(c for ln, pg in zip(body.lines, body.pages) if pg == page for c in ln if c.isalnum())
    notes = " ".join(f"{n} {n} {body.footnotes[n]}" for n, pg in body.footnote_pages.items() if pg == page)
    furniture = collections.Counter(c for ln in [*body.furniture.get(page, []), notes] for c in ln if c.isalnum())
    assert not (mine - theirs), list((mine - theirs).items())[:5]
    assert not (theirs - mine - furniture), list((theirs - mine - furniture).items())[:5]


def _shape_ok(served, tagged):
    """The served rows (cells per row) against the tagged ones: the same; or one more at the top (a repeated header, or the
    tail of a row that began on the page before, which the tags count on that page); or the tags' own caption row first;
    or the same rows with some cells that span columns (tagged fewer cells, served padded)."""
    wider = lambda a, b: all(x >= y for x, y in zip(a, b))
    return (served == tagged or (len(served) == len(tagged) + 1 and served[1:] == tagged)
            or (tagged[:1] == [1] and len(served) == len(tagged) - 1 and wider(served, tagged[1:]))
            or (len(served) == len(tagged) and wider(served, tagged)))


def test_a_wrapped_cell_keeps_its_sentence_in_the_first_row_of_ps23_6_table_1():
    # the cell used to read "Risk warnings and | We will shorten the main risk warning. We will also modify the risk associated risk | ..."
    body, _, _ = built("fca-ps23-6")
    row = next(ln for ln, pg in zip(body.lines, body.pages) if pg == 9 and ln.startswith("Risk warnings and associated risk summaries"))
    label, cell = row.split(" | ")
    assert label == "Risk warnings and associated risk summaries"
    assert cell.startswith("We will shorten the main risk warning. We will also modify the risk warning and risk summary wording")
    assert cell.endswith("developments and business model changes.")


def test_a_header_repeated_over_the_tail_of_a_row_is_its_own_row_in_gc26_7():
    body, _, _ = built("fca-gc26-7")
    rows = [ln for ln, pg in zip(body.lines, body.pages) if pg == 18 and "|" in ln]
    assert rows[0] == "Risk category | Examples" and rows[1].startswith("| chains as a layering")
