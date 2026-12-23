"""Cut a page's words into the cells of its tagged tables: the publisher's own rows and cells.

Poppler reads a table cell by cell or line by line; neither keeps a wrapped cell whole when its neighbour's lines sit
between its own. A tagged PDF says which text is which cell (`common.pdf_tags`: Table > TR > TD > marked content), and each
piece of text on the page carries the id of its marked content (`common.pdf_ops.Show.mcid`). So a poppler word belongs to
the piece of text that starts at or left of it on its own baseline, and that piece to its cell: no gap, row top or label
position is guessed. A cell is its words in the publisher's own order. Used by the FCA and JMLSG readers, which add
whatever is specific to them (separators, where the rows go among the page's other lines).

Words that no tagged cell owns (a margin number, a footnote marker the reader removes, text outside any table) are left to
the caller.
"""

import bisect
import collections
from dataclasses import dataclass, field

from common.pdf_ops import read_page
from common.pdf_tags import tagged_tables

ASCENT_MIN = 0.45  # a baseline lies at least this far down its word's box (the font's ascent over its depth, 0.65 to 0.9)
LINE_TOLERANCE = 4.0  # pt: baselines this close are one line (a raised or lowered run, a cell centred beside its label)
COLUMN_TOLERANCE = 30.0  # pt: cells whose text starts this close are one column (a centred cell sits a little off its column's edge)


@dataclass
class CutTable:
    starts: list[float]  # left edge of each column
    rows: list[tuple[float, list[list]]] = field(default_factory=list)  # (top y of the row's words, [words of column 0, 1, ...])
    words: set[int] = field(default_factory=set)  # ids of the words of its cells
    tail: bool = True  # nothing but the table's last row is on the page

    def is_data(self, number=None) -> bool:
        """False for a tagged table that is only layout: one column (a box), or no more than the last row's words in one
        column (on a page after the table's, these are the paragraphs that follow it, which Word tags as more of that row),
        or, where the document says what a paragraph number looks like (`number`, a compiled pattern), one with a paragraph
        number in a cell of its own, which is the text itself set in cells."""
        used = {c for _, cols in self.rows for c, cell in enumerate(cols) if cell}
        return len(self.starts) > 1 and (len(used) > 1 or not self.tail) and not (number and any(
            number.fullmatch(" ".join(w.text for w in cell)) for _, cols in self.rows for cell in cols if cell))


def _misplaced_rows(columns: dict[int, list[int]], left: dict[tuple[int, int], float]) -> set[int]:
    """Rows whose tags the page contradicts: a cell tagged into a later column starts as far left as an earlier column does
    (JMLSG Part II 20.29: the last row's label is tagged second, after an empty cell, and printed first). `left` is where
    each (row, cell) on the page starts. Such a row is placed by position."""
    first: dict[int, float] = {}
    for (r, c), x in left.items():
        if r in columns:
            first[columns[r][c]] = min(first.get(columns[r][c], x), x)
    return {r for (r, c), x in left.items() if r in columns and any(col < columns[r][c] and x <= at + 2 for col, at in first.items())}


def column_starts(xs: list[float]) -> list[float]:
    starts: list[float] = []
    for x in sorted(xs):
        if not starts or x - starts[-1] > COLUMN_TOLERANCE:
            starts.append(x)
    return starts


def reading_order(placed) -> list:
    """The words [(word, baseline, size)] of one cell, in reading order: by printed line (baselines within half a font size of
    the line's first), left to right on it. Not the order of the cell's tags nor of the page's content stream, which are not
    always the order on the page (a cell's paragraphs can be tagged in another order than they are set in)."""
    out: list = []
    line: list = []
    for w, base, size in sorted(placed, key=lambda p: p[1]):
        if line and base - line[0][1] > 0.5 * size:
            out.extend(v for v, _ in sorted(line, key=lambda t: t[0].x0))
            line = []
        line.append((w, base))
    out.extend(v for v, _ in sorted(line, key=lambda t: t[0].x0))
    return out


class TaggedTables:
    """The tagged tables of one PDF, read once."""

    def __init__(self, pdf_path):
        import pypdf

        self.reader = pypdf.PdfReader(str(pdf_path))
        self.tables = tagged_tables(self.reader)

    def has_tables(self, page_index: int) -> bool:
        return any(page_index in t.pages for t in self.tables)

    def claims(self, page_index: int, shows) -> dict[int, tuple[int, int, int, int]]:
        """mcid -> (table, row, cell, place in the cell) for the marked content of the page's tagged cells. A table's tags
        are read, not trusted: Word tags the paragraphs that follow a table as more of its last cell. A table's text is the
        run of the page's content up to the first text that is not one of its cells (page furniture apart); what its cells
        claim after that is the body's, and is left out."""
        owner = {}
        for t, table in enumerate(self.tables):
            for r, row in enumerate(table.rows):
                for c, cell in enumerate(row.cells):
                    for k, (pg, mcid) in enumerate(cell.refs):
                        if pg == page_index:
                            owner[mcid] = (t, r, c, k)
        started: set[int] = set()
        ended: set[int] = set()
        for s in shows:
            if s.artifact is not None or s.blank:
                continue
            if s.mcid in owner:
                t = owner[s.mcid][0]
                if t in ended:
                    owner = {m: v for m, v in owner.items() if m != s.mcid}
                else:
                    started.add(t)
            else:
                ended |= started
        return owner

    def cut(self, page_index: int, words, stop: float | None = None) -> list[CutTable]:
        """The tagged tables of one page, cut into the cells of `words` (anything with x0, y0, y1, text). A word whose
        piece of text belongs to no tagged cell, or lies at or below `stop`, is in no table. [] if the page is untagged
        or rotated. A caller that finds a table is only a layout (a box, a numbered paragraph set in cells) leaves its words."""
        page = self.reader.pages[page_index]
        if int(page.get("/Rotate", 0) or 0) % 360 or not self.has_tables(page_index):
            return []
        height = float(page.mediabox.height) + float(page.mediabox.bottom)
        shows = [s for s in read_page(page) if not s.blank]
        owner = self.claims(page_index, shows)
        by_line: dict[int, list] = {}
        for s in shows:  # (text with no tag at all, an artifact, is here too: a word is its, not the neighbour cell's)
            by_line.setdefault(int(height - s.y), []).append(s)
        left: dict[tuple[int, int, int], float] = {}  # (table, row, cell) -> where its text starts
        for s in shows:
            if s.mcid in owner:
                key = owner[s.mcid][:3]
                left[key] = min(left.get(key, s.x), s.x)
        placed: dict[tuple[int, int, int], list] = {}
        # Each word is the piece of text that starts at or left of it on its own baseline. A word's box is taller than its
        # line is deep, and rows of a table sit a few points apart, so more than one baseline can pass. What tells the
        # right one is that a font and size give every word the same box: its height over the size, and how far down the
        # box the baseline lies. The page's own words say what these are for each font and size.
        candidates = []
        seen: dict[tuple, tuple[collections.Counter, collections.Counter]] = collections.defaultdict(
            lambda: (collections.Counter(), collections.Counter()))
        for w in words:
            if stop is not None and w.y0 >= stop or w.y1 <= w.y0:
                continue
            near = sorted((s for line in range(int(w.y0) - 1, int(w.y1) + 2) for s in by_line.get(line, ())
                           if w.y0 + ASCENT_MIN * (w.y1 - w.y0) <= height - s.y <= w.y1 + 0.5 and s.x <= w.x0 + 2),
                          key=lambda s: -s.y)
            found: dict[float, object] = {}  # the show a word is part of on each of the baselines in its box (shows less than
            for s in near:  # 4pt apart are one line: a label and a cell of the same row)
                base = height - s.y
                key = next((k for k in found if abs(k - base) <= LINE_TOLERANCE), base)
                if key not in found or (s.x, s.ordinal) > (found[key].x, found[key].ordinal):
                    found[key] = s
            if found:
                candidates.append((w, found))
                for base, s in found.items() if len(found) == 1 else ():  # (only where nothing else competes)
                    height_of, down = seen[(s.font, round(s.size, 1))]
                    height_of[round((w.y1 - w.y0) / s.size, 1)] += 1
                    down[round((base - w.y0) / (w.y1 - w.y0), 2)] += 1
        usual = {k: (h.most_common(1)[0][0], d.most_common(1)[0][0]) for k, (h, d) in seen.items()}

        def misfit(w, base, s):
            if (s.font, round(s.size, 1)) not in usual:
                return (False, 0.0)
            box, down = usual[(s.font, round(s.size, 1))]
            return (abs((w.y1 - w.y0) / s.size - box) > 0.15, abs((base - w.y0) / (w.y1 - w.y0) - down))
        for w, found in candidates:
            base = min(found, key=lambda b: misfit(w, b, found[b]))
            best = found[base]
            if best.mcid in owner:
                t, r, c, _ = owner[best.mcid]
                placed.setdefault((t, r, c), []).append((w, base, best.size))
        out: list[CutTable] = []
        for t in sorted({key[0] for key in placed}):
            # A cell's column is the one its tags give it. Where the tags make no full grid (a heading row of one cell over two
            # columns, with no span declared), the rows that have every cell still say which column each is; the other rows, and
            # one the page contradicts, are placed by where their text starts. (A right-aligned or centred cell starts well
            # inside its column, so position is the last resort.)
            tagged_rows, here = self.tables[t].rows, {(r, c): x for (tt, r, c), x in left.items() if tt == t}
            grid = self.tables[t].columns()
            most = max(len(row.cells) for row in tagged_rows)
            columns: dict[int, list[int]] = (dict(enumerate(grid)) if grid else
                                             {r: list(range(most)) for r, row in enumerate(tagged_rows) if len(row.cells) == most})
            for r in _misplaced_rows(columns, here):
                del columns[r]
            edge: dict[int, float] = {}
            for (r, c), x in here.items():
                if r in columns:
                    edge[columns[r][c]] = min(edge.get(columns[r][c], x), x)
            if edge:
                width = max(p + c.colspan for places, row in zip(grid, tagged_rows) for p, c in zip(places, row.cells)) if grid else most
                starts = []
                for c in range(width):  # (a column with no text on this page takes the start of the one before it)
                    starts.append(edge.get(c, starts[-1] if starts else min(edge.values())))
            else:
                columns, starts = {}, column_starts(list(here.values()))
            rows: dict[int, list[list]] = {}
            for (tt, r, c), ws in sorted(placed.items()):
                if tt == t:
                    col = columns[r][c] if r in columns else bisect.bisect_left(starts, starts[max(bisect.bisect_right(starts, left[(t, r, c)] + 2) - 1, 0)])
                    cols = rows.setdefault(r, [[] for _ in starts])
                    cols[col].extend(reading_order(ws))
            table = CutTable(starts)
            table.words = {id(w) for (tt, _, _), ws in placed.items() if tt == t for w, _, _ in ws}
            table.tail = set(rows) <= {len(self.tables[t].rows) - 1}
            for r in sorted(rows):
                cols = rows[r]
                while not grid and r not in columns and not cols[-1]:  # (no cells there, or a cell that spans to the right edge)
                    cols.pop()
                table.rows.append((min(w.y0 for col in cols for w in col), cols))
            out.append(table)
        return out


def bands_outside(tables, height: float) -> list[tuple[float, float]]:
    """The (top, bottom) strips of a page that hold none of its `tables` [(top, bottom, ...)], in order down the page."""
    out, at = [], 0.0
    for top, bottom in sorted((t[0], t[1]) for t in tables):
        if top - at > 1:
            out.append((at, top))
        at = max(at, bottom)
    if height - at > 1:
        out.append((at, height))
    return out


def poppler_outside_tables(pdf, page: int, tables, width: int = 2000, height: float = 2000.0) -> str:
    """`pdftotext -layout` of a page without the strips its cell-read `tables` stand in (the whole page if it has none): a
    second reader for the rest of a page whose table is read by cell. (Default units are points; the strip past the page's
    own edge is empty.)"""
    import subprocess

    out = []
    for top, bottom in bands_outside(tables, height) if tables else [(None, None)]:
        crop = [] if top is None else ["-x", "0", "-y", str(round(top)), "-W", str(width), "-H", str(max(round(bottom) - round(top), 1))]
        out.append(subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), *crop, str(pdf), "-"],
                                  capture_output=True, text=True, check=True).stdout)
    return "\n".join(out)
