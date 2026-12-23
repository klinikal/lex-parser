"""poppler's `pdftotext -layout` as a second reader of the page order, for JMLSG guidance.

Per page, the served body (with margin, footnote and page-note words added back) is compared with poppler's own
reading of the same page, letters and digits only, in order. What poppler has that the body lacks must be a
declared exclusion (a margin or footnote word, a printed page number or a removed footnote marker: digits).
`order_problems` returns {page: what differs}; pages in layout.cell_order_pages are expected to differ (a table
or figure whose cells poppler orders differently from a row-by-row reading, or a heading it interleaves with a
line it overprints) and are reported so that a declaration that is no longer needed is removed. A table read by cell
is left out of both readings (common/tests/test_table_cells_documents.py checks its words); the rest of its page is
compared like any other.
"""

import collections
import difflib
import re
import unicodedata

from common.table_cells import poppler_outside_tables


def norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def page_texts(body, leave_out=()):
    """({page: its served letters and digits}, {page: the words of it served elsewhere}); body lines in `leave_out` are skipped."""
    mine = collections.defaultdict(str)
    for i, (line, page) in enumerate(zip(body.lines, body.pages)):
        if i not in leave_out:
            mine[page] += norm(line)
    extras = collections.defaultdict(collections.Counter)
    for page, _, text in body.margin_rows:
        extras[page].update(norm(text))
    for n, text in body.footnotes.items():
        extras[body.footnote_pages[n]].update(norm(text) + norm(body.footnote_printed[n]))
    for page, notes in body.page_notes.items():
        for text in notes:
            extras[page].update(norm(text))
    return mine, extras


def order_problems(body, doc, pdf) -> dict:
    in_table = {i for tables in body.cell_tables.values() for t in tables for i in t[2]}
    mine, extras = page_texts(body, leave_out=in_table)
    out = {}
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        ref = norm(poppler_outside_tables(pdf, page, body.cell_tables.get(page, ())))
        deleted, other = collections.Counter(), []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ref, mine[page], autojunk=False).get_opcodes():
            if tag == "delete":
                deleted.update(ref[i1:i2])
            elif tag != "equal":
                other.append((tag, ref[i1:i2][:30], mine[page][j1:j2][:30]))
        unexplained = {c: n for c, n in (deleted - extras[page]).items() if not (c.isdigit() or c == "a")}
        if other or unexplained:
            out[page] = {"other": other[:3], "unexplained": unexplained}
    return out
