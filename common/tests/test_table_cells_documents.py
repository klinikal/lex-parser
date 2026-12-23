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

import functools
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


def _raw(tagged: TaggedTables, cell) -> str:
    """A cell's own text, for a short cell (a number); "" for a longer one, which needs no reading."""
    if not 0 < len(cell.refs) < 3:
        return ""
    pg = cell.refs[0][0]
    page = tagged.reader.pages[pg]
    return render(page, {s.ordinal for s in _shows(tagged, pg) if s.mcid in {m for p, m in cell.refs if p == pg}}).strip()


@functools.lru_cache(maxsize=4096)
def _shows(tagged: TaggedTables, pg: int):
    return read_page(tagged.reader.pages[pg])


def _alnum(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_every_cell_is_served_under_its_own_column_with_its_figures(case):
    """Each row of a table whose tags make a full grid is one served line with a place for every column, each cell in the
    column its tags give it and a blank cell left blank. Letters AND digits: a value under the wrong heading, or a wrong
    figure, fails. The cells are read here from the tags directly, not through the reader's `claims`."""
    doc, _, body, pdf = built(*case)
    tagged = TaggedTables(pdf)
    declared = set(getattr(doc.layout, "decoration_pages", ()))
    figures = {f.page for f in getattr(doc.layout, "figures", ()) if f.area is not None}
    notes = {str(n) for n in getattr(body, "footnotes", {})}
    lines: dict[int, list[list[str]]] = {}
    for line, page in zip(body.lines, body.pages):
        if "|" in line:
            lines.setdefault(page, []).append([_alnum(c) for c in line.split("|")])
    wrong, checked = [], 0
    for table in tagged.tables:
        grid = table.columns()
        if not grid or max(map(max, filter(None, grid)), default=0) < 1:
            continue
        if any(re.fullmatch(r"\d+[A-Z]?\.\d+", _raw(tagged, cell)) for row in table.rows for cell in row.cells):
            continue  # numbered paragraphs set in cells: the text itself, served as paragraphs, not a data table
        for pg in table.pages:
            if not doc.layout.first_page <= pg + 1 <= doc.layout.last_page or pg + 1 in declared | figures:
                continue
            page = tagged.reader.pages[pg]
            shows = read_page(page)
            loose = "".join(_alnum(ln) for ln, n in zip(body.lines, body.pages) if n == pg + 1 and "|" not in ln)
            for places, row in zip(grid, table.rows):
                width = max(p + c.colspan for ps, r in zip(grid, table.rows) for p, c in zip(ps, r.cells))
                want = [""] * width
                for at, cell in zip(places, row.cells):
                    ids = {m for p, m in cell.refs if p == pg}
                    want[at] = _alnum(render(page, {s.ordinal for s in shows if s.mcid in ids})) if ids else ""
                if not any(want):
                    continue
                if row is table.rows[-1] and not any(want[:-1]) and want[-1][:40] in loose:
                    continue  # paragraphs after the table, tagged as more of its last cell, on a later page
                checked += 1
                if not any(_same_row(want, got, notes, loose if row is table.rows[-1] else None) for got in lines.get(pg + 1, [])):
                    wrong.append((pg + 1, [w[:24] for w in want]))
    assert not wrong, f"{len(wrong)} of {checked} rows, e.g. {wrong[:12]}"


def _same_row(want: list[str], got: list[str], notes: set[str], after: str | None = None) -> bool:
    """`after`: for a table's last row, the page's text outside tables. Word tags the paragraphs after a table as more of its
    last cell, so what that cell has beyond the served one must be served there."""
    if len(want) != len(got):
        return False
    if after and got[-1] and want[-1] != got[-1] and want[-1].startswith(got[-1]) and want[-1][len(got[-1]):][:40] in after:
        want = [*want[:-1], got[-1]]
    for w, g in zip(want, got):
        if w != g and not _less_a_note(w, g, notes):
            return False
    return True


def _less_a_note(want: str, got: str, notes: set[str]) -> bool:
    """The PDF's cell carries a footnote's marker that is served as the note's number: `want` is `got` with one declared
    note's number in it."""
    return any(want[:i] + want[i + len(n):] == got for n in notes for i in range(len(want)) if want.startswith(n, i))
