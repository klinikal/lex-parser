"""Cut a page's words into the cells of a tagged table (the publisher's own rows and columns).

Poppler reads a table cell by cell or line by line; neither keeps a wrapped cell whole when its neighbour's lines sit
between its own. Given the words of the table (anything with x0, y0, x1, y1 and text) and the rows the PDF's tags declare
(`common.pdf_tags.tagged_page_tables`), a word belongs to the row that starts at or above it and to the column whose
left edge is the last at or left of it, so a cell is simply its words in reading order. Used by the FCA and JMLSG readers.
"""

COLUMN_TOLERANCE = 30.0  # pt: left edges this close are one column (centred cells sit a little off their column's edge)
ROW_LEAD = 12.0  # pt: a row's text starts this far under the top of its first line box (baseline to line top)


def column_starts(table) -> list[float]:
    xs = sorted(x for _, cells in table.rows for x in cells)
    starts: list[float] = []
    for x in xs:
        if not starts or x - starts[-1] > COLUMN_TOLERANCE:
            starts.append(x)
    return starts


def in_table(word, table) -> bool:
    # (and not left of the table: a paragraph's margin number beside it is not a cell)
    return table.top - 2 <= word.y0 <= table.bottom + 2 and word.x0 >= min(column_starts(table)) - 6


def cut_cells(words, table, gap: float = 5.0):
    """[(row top y, [[words of cell 1], [words of cell 2], ...])] for the words of one tagged table. A line that runs on
    across a column edge with no gap (a cell spanning two columns) is kept whole in its first column."""
    starts = column_starts(table)
    tops = [y - ROW_LEAD for y, _ in table.rows]

    def col(x):
        return max((i for i, s in enumerate(starts) if s <= x + 12), default=0)

    grid = [[[] for _ in starts] for _ in tops]
    by_line: dict = {}
    for w in words:
        by_line.setdefault(getattr(w, "line", id(w)), []).append(w)
    for line in by_line.values():
        line.sort(key=lambda w: w.x0)
        seg = [line[0]]
        pieces = []
        for w in line[1:]:
            if col(w.x0) != col(seg[-1].x0) and w.x0 - seg[-1].x1 > gap:
                pieces.append(seg)
                seg = []
            seg.append(w)
        pieces.append(seg)
        for piece in pieces:
            y = min(w.y0 for w in piece)
            k = max((i for i, t in enumerate(tops) if t - 3 <= y), default=0)
            grid[k][col(piece[0].x0)].append((y, piece))
    out = []
    for k, cells in enumerate(grid):
        out.append((tops[k], [[w for _, p in sorted(c, key=lambda t: (t[0], t[1][0].x0)) for w in p] for c in cells]))
    return out
