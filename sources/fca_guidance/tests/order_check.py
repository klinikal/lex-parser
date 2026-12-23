"""Reading ORDER against poppler, page by page: the check the gate and a word-set comparison cannot make.

A unit's words served under the wrong paragraph number leave every count and every word set unchanged. Each page that
is not a row-read table page must have its served words in the same order as `pdftotext -layout` reads them, with
the page's own furniture removed; a page where words MOVE (the same words deleted in one place and inserted in another) is either fixed (`FcaLayout.y_order_pages`) or declared
(`block_order_pages`, a figure whose boxes are read whole) and the test names which.

What it does not see: a block that moves but lands beside text that also differs (a "replace", not a pure
deletion and insertion), and a reordering inside a page that is read as a table (cells joined by " | ").
"""

import collections
import subprocess

from common.table_cells import poppler_outside_tables


def order_problems(body, doc, pdf):
    """Pages whose served words are in a different ORDER from poppler -layout's, not just a different set."""
    import difflib

    by = collections.defaultdict(list)
    in_table = {i for tables in body.cell_tables.values() for t in tables for i in t[2]}
    for i, (line, page) in enumerate(zip(body.lines, body.pages)):
        if i not in in_table:
            by[page].append(line)
    bad = {}
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        if page in body.table_pages and page not in body.cell_tables:
            continue  # cells are joined by row: the existing, documented reading
        # (a table read by cell is left out of both readings; the rest of its page is compared like any other)
        text = poppler_outside_tables(pdf, page, body.cell_tables.get(page, ()))
        # the page's own furniture (running head, footer, page number) is in poppler's text and not served: those
        # are deletions with nothing inserted, which is not a reordering and is ignored below
        theirs = [t for t in text.replace("\x07", "").split() if t not in ("•", "|")]
        mine = [t for t in " ".join(by[page]).split() if t not in ("•", "|")]
        dels, ins = collections.Counter(), collections.Counter()
        for op, a, b, c, d in difflib.SequenceMatcher(None, theirs, mine, autojunk=False).get_opcodes():
            # a "replace" is a local difference (a footnote marker glued to a word); words that MOVE are a pure
            # deletion in one place and a pure insertion in another
            if op in ("delete", "insert"):
                dels.update(theirs[a:b])
                ins.update(mine[c:d])
        if dels & ins:
            bad[page] = sorted((dels & ins).elements())[:8]
    return bad




def closing_hits(body, doc, pdf):
    """Closing text after a bullet list, read from poppler -layout alone (independent of the extractor's own
    record): in a blank-line block holding "•" lines, a line after the last bullet's wrapped lines that sits at the
    block's base indent. Returns (page, text of that line) for each. Not read on table or block-ordered pages."""
    import re

    # a page with a diagram left out is read as a figure page (no closing blocks), as the extractor reads it
    skip = set(body.table_pages) | set(doc.layout.block_order_pages) | {f.page for f in doc.layout.figures if f.area}
    hits = []
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        if page in skip:
            continue
        text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
                              capture_output=True, text=True, check=True).stdout
        for blk in re.split(r"\n\s*\n", text):
            ls = [ln for ln in blk.split("\n") if ln.strip()]
            if not any(ln.lstrip().startswith("•") for ln in ls):
                continue

            def ind(line):
                return len(line) - len(line.lstrip())

            m = re.match(r"(\s*)(\d{1,2}\.\d{1,3}\S*)(\s+)", ls[0])
            base = len(m.group(0)) if m else ind(ls[0])
            last = max(i for i, ln in enumerate(ls) if ln.lstrip().startswith("•"))
            after = ls[last + 1:]
            k = 0
            while k < len(after) and ind(after[k]) > base + 1:
                k += 1
            close = after[k:]
            own = r"|" + doc.layout.marker_pattern if doc.layout.marker_pattern else ""  # a number printed in the layout's own shape
            if close and not re.match(r"\s*(\d{1,2}\.\d{1,3}|[A-Z][a-z]+ \d|Q\d" + own + ")", close[0]) and ind(close[0]) <= base + 1:
                hits.append((page, close[0].strip()))
    return hits
