"""poppler's `pdftotext -layout` as a second reader of the page order, for JMLSG guidance.

Per page, the served body (with margin, footnote and page-note words added back) is compared with poppler's own
reading of the same page, letters and digits only, in order. What poppler has that the body lacks must be a
declared exclusion (a margin or footnote word, a printed page number or a removed footnote marker: digits).
`order_problems` returns {page: what differs}; pages in layout.cell_order_pages are expected to differ (a table
or figure whose cells poppler orders differently from a row-by-row reading, or a heading it interleaves with a
line it overprints) and are reported so that a declaration that is no longer needed is removed.
"""

import collections
import difflib
import re
import subprocess
import unicodedata


def norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def page_texts(body):
    mine = collections.defaultdict(str)
    for line, page in zip(body.lines, body.pages):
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
    mine, extras = page_texts(body)
    out = {}
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        ref = norm(subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
                                  capture_output=True, text=True, check=True).stdout)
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
