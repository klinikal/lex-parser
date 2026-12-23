"""A tagged PDF's own table structure: Table > TR > TH/TD > marked content.

A PDF exported from Word or InDesign carries a structure tree next to the
page content: the publisher's declaration of which text is a table, which of
its rows, and which cell of the row. Marked-content ids (MCIDs) tie each cell
to the operands of a page (`common/pdf_ops.Show.mcid`).

This is the source of table rows for a layout that declares `tables="tagged"`.
It is read, not trusted: `check_guidance_document` (common/invariants.py, step 2c)
re-derives the rows from the text positions alone (a different method) and
fails when the two disagree. A PDF with no structure tree yields no tables;
a layout that declares tagged tables then fails loudly instead of flattening.
"""

from dataclasses import dataclass, field


@dataclass
class Cell:
    kind: str  # "TH" | "TD"
    refs: list[tuple[int, int]] = field(default_factory=list)  # (0-based page index, MCID), print order
    colspan: int = 1
    rowspan: int = 1


@dataclass
class Row:
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Table:
    rows: list[Row] = field(default_factory=list)

    def columns(self) -> list[list[int]] | None:
        """The column each cell of each row starts in, from the tags alone (a cell that spans columns or rows takes their
        places), or None if they do not make a full grid: rows of different widths, which only the page can settle."""
        out: list[list[int]] = []
        held: dict[int, int] = {}  # column -> rows a cell above still covers
        widths = set()
        for row in self.rows:
            taken = {c for c, n in held.items() if n > 0}
            held = {c: n - 1 for c, n in held.items() if n > 1}
            at, places = 0, []
            for cell in row.cells:
                while at in taken:
                    at += 1
                places.append(at)
                for c in range(at, at + cell.colspan):
                    taken.add(c)
                    if cell.rowspan > 1:
                        held[c] = cell.rowspan - 1
                at += cell.colspan
            out.append(places)
            widths.add(max(taken, default=-1) + 1 if len(taken) == max(taken, default=-1) + 1 else -1)
        return out if len(widths) == 1 and -1 not in widths else None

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

    def span(node, key) -> int:
        attrs = node.get("/A")
        attrs = attrs.get_object() if hasattr(attrs, "get_object") else attrs
        for a in attrs if isinstance(attrs, list) else [attrs]:
            a = a.get_object() if hasattr(a, "get_object") else a
            if hasattr(a, "get") and a.get(key) is not None:
                return max(int(a[key]), 1)
        return 1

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
            cell.colspan, cell.rowspan = span(node, "/ColSpan"), span(node, "/RowSpan")
            table.rows[-1].cells.append(cell)
            return
        for kid in kids_of(node):
            kid = kid.get_object() if hasattr(kid, "get_object") else kid
            if hasattr(kid, "get") and not isinstance(kid, int):
                walk(kid, page, table)

    walk(root, None, None)
    return out
