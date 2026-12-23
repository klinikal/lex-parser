"""Tables read cell by cell (`FcaLayout.cell_order_pages`): no word of a page is lost or added.

That each cell is served WHOLE and each row's cells in order is `common/tests/test_table_cells_documents.py` (documents tier,
every FCA table). This file used to compare the number of rows and cells with the tags, which a row with its cells' words
mixed passed; it keeps the check on letters, and that a page the PDF does not tag is still read by its geometry.

Independent sources: the PDF's own table tags (`common/pdf_tags.py`) and pdftotext's words for the page."""

import collections
import subprocess

import pypdf
import pytest

from common.pdf_tags import tagged_tables
from sources.fca_guidance.documents import DOCUMENTS
from sources.fca_guidance.tests.conftest import built, fixture_pdf

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

SLUGS = sorted(s for s, d in DOCUMENTS.items() if d.layout.cell_order_pages)
# a figure the PDF does not tag as a table (a diagram of three boxes in columns): rows are read from the page, not the tags
UNTAGGED = {("fca-ps23-6", 12)}


def _pages(slug):
    return [(slug, p) for p in DOCUMENTS[slug].layout.cell_order_pages]


@pytest.mark.parametrize("slug,page", [c for s in SLUGS for c in _pages(s)])
def test_no_word_of_a_cell_read_page_is_lost_or_added(slug, page):
    body, _, doc = built(slug)
    served = [ln for ln, pg in zip(body.lines, body.pages) if pg == page and "|" in ln]
    if (slug, page) in UNTAGGED:
        reader = pypdf.PdfReader(str(fixture_pdf(slug)))
        tagged = [r for t in tagged_tables(reader) for r in t.rows if (page - 1) in {p for c in r.cells for p, _ in c.refs}]
        assert tagged == [] and len(served) >= 2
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
