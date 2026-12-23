"""Every table the FCA and JMLSG (Parts II and III) guidance serves keeps each cell whole, in its own row, in order.

The PDF's own table tags are the independent source: for each tagged cell, pypdf's text of just that cell's marked content
(`common.pdf_ops.render`), which is not read by poppler and not cut by our reader. Two things must hold of the served lines
(`body.lines`, letters only, a table's columns marked "|"):

* each cell, on each page it is on, is served WHOLE: its letters run on unbroken, with no column mark and no word of a
  neighbouring cell inside them;
* each row's cells are served in order, one directly after the other, on every page the row is on.

The earlier check (`sources/fca_guidance/tests/test_cell_order.py`) counted rows and cells and never read the words in them:
a row served with its cells' words mixed passed.

Needs the licensed PDFs (skipped when absent) and poppler; deselected by default (`-m documents`).
"""

import re
import unicodedata

import pytest

from common.pdf_ops import read_page, render
from common.table_cells import TaggedTables
from common.tests.guidance_support import built, cases

pytestmark = pytest.mark.documents

CASES = [c for c in cases() if c[0] == "fca" or c[1] in ("jmlsg-part-2", "jmlsg-part-3")]

# Every exemption is a (document, page) with the reason it is a false alarm, never a way to pass. A page listed here is
# still checked for the other test; each reason names what the tags say that the page does not show.
NOT_WHOLE: dict[tuple[str, int], str] = {}
NOT_IN_ORDER: dict[tuple[str, int], str] = {}


def letters(text: str, keep_bar: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[^A-Za-z|]" if keep_bar else r"[^A-Za-z]", "", text)


def _pieces(tagged: TaggedTables, first: int, last: int):
    """[(page, table, row, [letters of each cell of the row on this page, in cell order])]: what each tagged row has on each
    page, as pypdf spells the cells' own marked content. A table's claim on the paragraphs after it is not a cell
    (`TaggedTables.claims`)."""
    out = []
    for pg in range(first - 1, last):
        if not tagged.has_tables(pg):
            continue
        page = tagged.reader.pages[pg]
        shows = read_page(page)
        cells: dict[tuple[int, int, int], set[int]] = {}
        for mcid, (t, r, c, _) in tagged.claims(pg, shows).items():
            cells.setdefault((t, r, c), set()).add(mcid)
        rows: dict[tuple[int, int], list[set[int]]] = {}
        for (t, r, c) in sorted(cells):
            rows.setdefault((t, r), []).append(cells[(t, r, c)])
        for (t, r), group in rows.items():
            out.append((pg + 1, t, r, [letters(render(page, {s.ordinal for s in shows if s.mcid in mcids})) for mcids in group]))
    return out


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_every_tagged_cell_is_served_whole_and_every_row_in_order(case):
    doc, _, body, pdf = built(*case)
    slug = case[1]
    served = "".join(letters(line, keep_bar=True) for line in body.lines)
    # JMLSG prints a paragraph's margin note (a regulation reference) in a cell of its own beside the paragraph; it is served
    # as that paragraph's margin note, not as a line of the body, so it is whole there and not in the row's order
    notes = "".join(letters(text) for _, _, text in getattr(body, "margin_rows", ()))
    served += notes
    bare = served.replace("|", "")
    tagged = TaggedTables(pdf)
    broken, disordered = [], []
    # a page declared decoration is not served (a cover block, the annexes of respondents and abbreviations), and so has no
    # cells to keep whole
    declared = set(getattr(doc.layout, "decoration_pages", ()))
    for page, table, row, texts in _pieces(tagged, doc.layout.first_page, doc.layout.last_page):
        if page in declared:
            continue
        texts = [t for t in texts if t]
        for cell in texts:
            if cell not in served and (slug, page) not in NOT_WHOLE:
                broken.append((page, table, row, cell[:70], "split by a column mark" if cell in bare else "not served whole"))
        texts = [t for t in texts if t not in notes]
        # a cell of one letter is a symbol (a tick, a bullet in a symbol font) that pypdf spells as a letter and that is
        # served as the letter or as the symbol: it may be there or not
        pattern = r"\|*".join(f"(?:{c})?" if len(c) == 1 else re.escape(c) for c in texts)
        if len(texts) > 1 and (slug, page) not in NOT_IN_ORDER and not re.search(pattern, served):
            if all(c in served for c in texts):  # (a broken cell is reported above)
                disordered.append((page, table, row, [c[:30] for c in texts]))
    assert not broken, f"{len(broken)} cells not whole, e.g. {broken[:60]}"
    assert not disordered, f"{len(disordered)} rows out of order, e.g. {disordered[:60]}"
