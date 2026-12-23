"""A tagged PDF's own table structure: Table > TR > TH/TD > marked content.

A PDF exported from Word or InDesign carries a structure tree next to the
page content: the publisher's declaration of which text is a table, which of
its rows, and which cell of the row. Marked-content ids (MCIDs) tie each cell
to the operands of a page (`common/pdf_ops.Show.mcid`).

This is the source of table rows for a layout that declares `tables="tagged"`.
It is read, not trusted: `check_guidance_tables` in common/invariants.py
re-derives the rows from the text positions alone (a different method) and
fails when the two disagree. A PDF with no structure tree yields no tables;
a layout that declares tagged tables then fails loudly instead of flattening.
"""

from dataclasses import dataclass, field


@dataclass
class Cell:
    kind: str  # "TH" | "TD"
    refs: list[tuple[int, int]] = field(default_factory=list)  # (0-based page index, MCID), print order


@dataclass
class Row:
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Table:
    rows: list[Row] = field(default_factory=list)

    @property
    def pages(self) -> list[int]:
        return sorted({p for r in self.rows for c in r.cells for p, _ in c.refs})


def tagged_tables(reader) -> list[Table]:
    """Every Table in the structure tree, in document order. [] if untagged."""
    try:
        root = reader.trailer["/Root"]["/StructTreeRoot"].get_object()
    except (KeyError, TypeError, AttributeError):
        return []
    page_index = {p.indirect_reference.idnum: i for i, p in enumerate(reader.pages)}
    out: list[Table] = []

    def kids_of(node):
        k = node.get("/K")
        if k is None:
            return []
        k = k.get_object() if hasattr(k, "get_object") else k
        return list(k) if isinstance(k, list) else [k]

    def collect(node, page, sink: Cell):
        """MCIDs under `node`, in order, with the page each one is on."""
        pg = node.get("/Pg")
        page = page_index[pg.idnum] if pg is not None else page
        for kid in kids_of(node):
            if isinstance(kid, int):
                sink.refs.append((page, kid))
                continue
            kid = kid.get_object() if hasattr(kid, "get_object") else kid
            if isinstance(kid, int):
                sink.refs.append((page, kid))
            elif kid.get("/Type") == "/MCR":
                p = kid.get("/Pg")
                sink.refs.append((page_index[p.idnum] if p is not None else page, int(kid["/MCID"])))
            elif "/S" in kid or "/K" in kid:
                collect(kid, page, sink)

    def walk(node, page, table):
        pg = node.get("/Pg")
        page = page_index[pg.idnum] if pg is not None else page
        role = str(node.get("/S", ""))
        if role == "/Table":
            table = Table()
            out.append(table)
        elif role == "/TR" and table is not None:
            table.rows.append(Row())
        elif role in ("/TH", "/TD") and table is not None and table.rows:
            cell = Cell(role.lstrip("/"))
            collect(node, page, cell)
            table.rows[-1].cells.append(cell)
            return
        for kid in kids_of(node):
            kid = kid.get_object() if hasattr(kid, "get_object") else kid
            if hasattr(kid, "get") and not isinstance(kid, int):
                walk(kid, page, table)

    walk(root, None, None)
    return out


def tagged_row_starts(reader, page_index: int) -> list[float]:
    """Where each tagged table row that has text on this page starts, as a baseline y in poppler's page coordinates (down
    from the top, in pt), in order. The publisher's own row boundaries: a row whose first column holds several paragraphs
    is one row here, which geometry alone cannot tell. [] if the page is untagged or rotated."""
    from common.pdf_ops import read_page

    page = reader.pages[page_index]
    if int(page.get("/Rotate", 0) or 0) % 360:
        return []
    height = float(page.mediabox.height) + float(page.mediabox.bottom)
    by_mcid: dict[int, list[float]] = {}
    for show in read_page(page):
        if show.mcid is not None and not show.blank:
            by_mcid.setdefault(show.mcid, []).append(height - show.y)
    starts = []
    for table in tagged_tables(reader):
        for row in table.rows:
            ys = [y for c in row.cells for pg, m in c.refs if pg == page_index for y in by_mcid.get(m, [])]
            if ys:
                starts.append(min(ys))
    return sorted(starts)


@dataclass
class PageTable:
    """One tagged table as it sits on a page, in poppler's coordinates (pt, down from the top)."""

    top: float
    bottom: float
    rows: list[tuple[float, list[float]]] = field(default_factory=list)  # (row start baseline y, left x of each cell)


def tagged_page_tables(reader, page_index: int) -> list[PageTable]:
    """The tagged tables that have text on this page: their vertical extent and, per row, where it starts and where each
    cell's text begins on the line. The publisher's own rows and cells, for a reader that must cut a page's words into
    cells. [] if the page is untagged or rotated."""
    from common.pdf_ops import read_page

    page = reader.pages[page_index]
    if int(page.get("/Rotate", 0) or 0) % 360:
        return []
    height = float(page.mediabox.height) + float(page.mediabox.bottom)
    by_mcid: dict[int, list[tuple[float, float, float]]] = {}
    for show in read_page(page):
        if show.mcid is not None and not show.blank:
            by_mcid.setdefault(show.mcid, []).append((show.x, height - show.y, show.size))
    out: list[PageTable] = []
    for table in tagged_tables(reader):
        rows, ys = [], []
        for row in table.rows:
            xs, ry = [], []
            for cell in row.cells:
                pts = [p for pg, m in cell.refs if pg == page_index for p in by_mcid.get(m, [])]
                if pts:
                    xs.append(min(x for x, _, _ in pts))
                    ry.extend(y for _, y, _ in pts)
                    ys.extend((y - s, y + 0.3 * s) for _, y, s in pts)
            if xs:
                rows.append((min(ry), xs))
        if rows:
            out.append(PageTable(min(a for a, _ in ys), max(b for _, b in ys), rows))
    return out
