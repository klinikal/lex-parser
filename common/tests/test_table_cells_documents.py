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


def _chars(text: str) -> str:
    """Everything but white space and hyphens (a wrapped word's hyphen is dropped or kept by a reviewed repair): figures keep
    their point, sign and currency."""
    return "".join(c for c in unicodedata.normalize("NFKC", text) if not c.isspace() and c.isprintable() and c not in "-\u2010\u2011\u00ad")


# (document, page, start of a cell): a row the PDF tags in the wrong columns, each read by eye and pinned by a test of its own
TAGGED_WRONG = {("jmlsg-part-2", 74, "assignmentofamember’sinte"), ("jmlsg-part-2", 248, "Anyotherinvestmentmanager")}  # sources/jmlsg/tests/test_cell_read.py


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_every_cell_is_served_under_its_own_column_with_its_figures(case):
    """Each tagged row is one served line with a place for every column, each cell in the column its tags give it and a blank
    cell left blank; no served line answers for two rows, and no served row on a page of tables is without a tagged one.
    Characters, not letters: a value under the wrong heading, a wrong figure or a lost decimal point fails. The cells are
    read here from the tags directly, not through the reader's `claims`. A table whose tags make no full grid is checked on
    the rows that have every cell; its other rows have no column in the tags to compare."""
    doc, data, body, pdf = built(*case)
    tagged = TaggedTables(pdf)
    skipped = set(getattr(doc.layout, "decoration_pages", ())) | {f.page for f in getattr(doc.layout, "figures", ()) if f.area is not None}
    notes = {str(n) for n in getattr(body, "footnotes", {})}
    numbers = {p["number"] for a in data["articles"] for p in a["paragraphs"] if p.get("number")}
    lines: dict[int, list[list[str]]] = {}
    for line, page in zip(body.lines, body.pages):
        if "|" in line:
            lines.setdefault(page, []).append([_chars(c) for c in line.split("|")])
    wrong, checked = [], 0
    unsure: set[int] = set()  # pages with a row that is not compared: a served row left over there may be that one
    for table in tagged.tables:
        grid = table.columns()
        most = max((len(r.cells) for r in table.rows), default=0)
        if most < 2:
            continue
        if any(_raw(tagged, cell) in numbers for row in table.rows for cell in row.cells):
            unsure |= {pg + 1 for pg in table.pages}
            continue  # the document's own numbered paragraphs set in cells: served as paragraphs, not a data table
        width = max(p + c.colspan for ps, r in zip(grid, table.rows) for p, c in zip(ps, r.cells)) if grid else most
        for pg in table.pages:
            if not doc.layout.first_page <= pg + 1 <= doc.layout.last_page or pg + 1 in skipped:
                continue
            page = tagged.reader.pages[pg]
            loose = "".join(_chars(ln) for ln, n in zip(body.lines, body.pages) if n == pg + 1 and "|" not in ln)
            for n, row in enumerate(table.rows):
                raw = [_read(tagged, page, pg, cell) for cell in row.cells]
                if not any(_chars(x) for x in raw):
                    continue
                if not grid and len(row.cells) < most:
                    unsure.add(pg + 1)
                    continue
                want = [""] * width
                for at, text in zip(grid[n] if grid else range(most), raw):
                    want[at] = text
                last = row is table.rows[-1]
                tail = _chars(want[-1])
                if last and not any(_chars(w) for w in want[:-1]) and len(tail) >= 25 and tail[:40] in loose:
                    continue  # paragraphs after the table, tagged as more of its last cell, on a later page
                if any((case[1], pg + 1, _chars(x)[:25]) in TAGGED_WRONG for x in raw):
                    unsure.add(pg + 1)
                    continue
                checked += 1
                got = next((g for g in lines.get(pg + 1, []) if _same_row(want, g, notes, loose if last else None)), None)
                if got is None:
                    wrong.append((pg + 1, [_chars(w)[:24] for w in want]))
                else:
                    lines[pg + 1].remove(got)
    assert not wrong, f"{len(wrong)} of {checked} rows, e.g. {wrong[:12]}"
    pages = {pg + 1 for t in tagged.tables for pg in t.pages} - unsure - skipped
    extra = [(p, [c[:24] for c in g]) for p, left in lines.items() if p in pages for g in left]
    assert not extra, f"{len(extra)} served rows that no tagged row accounts for, e.g. {extra[:12]}"


def _read(tagged: TaggedTables, page, pg: int, cell) -> str:
    ids = {m for p, m in cell.refs if p == pg}
    return render(page, {s.ordinal for s in _shows(tagged, pg) if s.mcid in ids}) if ids else ""


def _same_row(want: list[str], got: list[str], notes: set[str], after: str | None = None) -> bool:
    """`after`: for a table's last row, the page's text outside tables. Word tags the paragraphs after a table as more of its
    last cell, so what that cell has beyond the served one must be served there."""
    if len(want) != len(got):
        return False
    for i, (w, g) in enumerate(zip(want, got)):
        full = _chars(w)
        if full == g or g in _less_a_note(w, notes):
            continue
        rest = full[len(g):]
        if after and i == len(want) - 1 and g and full.startswith(g) and len(rest) >= 25 and rest[:40] in after:
            continue
        return False
    return True


def _less_a_note(want: str, notes: set[str]) -> set[str]:
    """The cell without its footnote markers, which are served as the notes' numbers: a declared note's number set directly on a
    word or its punctuation, or alone at the end of the cell. Never digits inside or at the start of a figure, or a number
    in running text ("up to 4 days")."""
    if not notes:
        return set()
    n = "(?:" + "|".join(sorted(notes, key=len, reverse=True)) + ")"
    marker = re.compile(rf"(?:(?<=[^\W\d_])|(?<=[^\W\d][.,;:)\u2019\u201d])){n}(?![\d.,%]*\d|[%\w])|(?<=\w)\s{n}\s*$")
    return {_chars(marker.sub("", want))}
