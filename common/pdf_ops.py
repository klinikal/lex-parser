"""Operand-level reading of one PDF page: where each piece of text sits.

pypdf's `extract_text` returns the page as lines and discards the geometry a
reader needs to tell a footnote number from a figure, a page number from a
paragraph, a table cell from the cell beside it. This module re-reads the
page's content stream operator by operator (pypdf's `visitor_operand_before`)
and records, for every text-showing operator (`Tj`, `TJ`, `'`, `"`):

    * its text, as the raw string operand(s)
    * x, y and effective font size (font size x text-matrix scale x CTM scale)
    * the marked-content context: the innermost MCID and, if inside an
      `/Artifact` (a tagged PDF's own declaration of page furniture), its
      subtype ("Header", "Footer", "")

WHY THE TEXT STATE IS TRACKED HERE rather than read from the matrix pypdf
passes the callback: after a `T*` pypdf moves the baseline by the leading
scaled by the font size a second time (ESMA35-43-3448 page 4: a line printed
at y=401 is reported at y=255). Positions are only as good as the tracker, so
this one follows the PDF specification (Tm, Td, TD, T*, TL, ', ") and
ignores nothing it does not understand silently: every position comes from
the operators above.

`render` is the other half: the text of just the chosen operands, produced by
pypdf itself with every other operand blanked, so a cell, a footnote or a
stretch of body is spelled exactly as pypdf spells the rest of the document
(same word spacing, same quirks) rather than by a second text engine.
"""

import math
from dataclasses import dataclass

SHOW_OPS = (b"Tj", b"TJ", b"'", b'"')


@dataclass(frozen=True)
class Show:
    ordinal: int  # 1-based among the text-showing operators of the page
    op: str
    text: str
    x: float
    y: float
    size: float  # effective size: what the reader sees, not the Tf operand
    mcid: int | None
    artifact: str | None  # None = not in an /Artifact; else its /Subtype ("" if untyped)
    font: str = ""  # the font's /BaseFont, e.g. "Arial-BoldMT"

    @property
    def emphasised(self) -> bool:
        """Bold or italic: how a PDF sets a heading apart without saying so."""
        f = self.font.lower()
        return any(w in f for w in ("bold", "italic", "oblique"))

    @property
    def number(self) -> int | None:
        """The operand as a number if it is nothing but ASCII digits."""
        t = self.text.strip()
        return int(t) if t.isascii() and t.isdigit() else None

    @property
    def blank(self) -> bool:
        return not self.text.strip()


def _text_of(op, args) -> str:
    if op == b"TJ":
        parts = args[0] if args else []
        return "".join(_as_str(p) for p in parts if not isinstance(p, (int, float)) and _is_stringlike(p))
    if op == b'"':
        return _as_str(args[2]) if len(args) > 2 else ""
    return _as_str(args[0]) if args else ""


def _is_stringlike(obj) -> bool:
    return isinstance(obj, (bytes, str)) or hasattr(obj, "original_bytes")


def _as_str(obj) -> str:
    if isinstance(obj, bytes):
        return obj.decode("latin-1")
    if hasattr(obj, "original_bytes"):
        return bytes(obj.original_bytes).decode("latin-1")
    return str(obj)


def _mul(a, b):
    """a x b for PDF 3x2 matrices as 6-lists."""
    return [
        a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5],
    ]


def _properties(page, props):
    """The dict a BDC's second operand denotes: inline, or a name looked up in
    the page's /Properties resource."""
    try:
        if hasattr(props, "get") and not isinstance(props, str):
            return props
        res = page["/Resources"].get_object()
        return res["/Properties"].get_object()[props].get_object()
    except Exception:  # an unresolvable property list carries no usable tag
        return {}


def _base_font(page, name) -> str:
    try:
        return str(page["/Resources"]["/Font"][name].get_object().get("/BaseFont", "")).lstrip("/")
    except Exception:  # a font we cannot resolve is just unnamed
        return ""


def read_page(page) -> list[Show]:
    """Every text-showing operand of `page` with its geometry and context."""
    shows: list[Show] = []
    font = {"name": ""}
    ident = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    state = {"tm": list(ident), "tlm": list(ident), "lead": 0.0, "fs": 1.0}
    stack: list[tuple[str, int | None, str | None]] = []  # (tag, mcid, artifact subtype)

    def move(tx, ty):
        tlm = _mul([1.0, 0.0, 0.0, 1.0, tx, ty], state["tlm"])
        state["tlm"], state["tm"] = tlm, list(tlm)

    def context():
        mcid = next((m for _, m, _ in reversed(stack) if m is not None), None)
        art = next((a for t, _, a in reversed(stack) if t == "Artifact"), None)
        return mcid, art

    def visit(op, args, cm, tm_pypdf):
        if op == b"BT":
            state["tm"], state["tlm"] = list(ident), list(ident)
        elif op == b"Tm":
            state["tm"] = [float(a) for a in args]
            state["tlm"] = list(state["tm"])
        elif op == b"Td":
            move(float(args[0]), float(args[1]))
        elif op == b"TD":
            state["lead"] = -float(args[1])
            move(float(args[0]), float(args[1]))
        elif op == b"TL":
            state["lead"] = float(args[0])
        elif op == b"T*":
            move(0.0, -state["lead"])
        elif op == b"Tf":
            state["fs"] = float(args[1])
            font["name"] = _base_font(page, args[0])
        elif op == b"BDC":
            tag = str(args[0]).lstrip("/")
            props = _properties(page, args[1]) if len(args) > 1 else {}
            mcid = props.get("/MCID") if hasattr(props, "get") else None
            sub = str(props.get("/Subtype", "")).lstrip("/") if tag == "Artifact" and hasattr(props, "get") else None
            stack.append((tag, int(mcid) if mcid is not None else None, sub))
        elif op == b"BMC":
            stack.append((str(args[0]).lstrip("/"), None, "" if str(args[0]) == "/Artifact" else None))
        elif op == b"EMC":
            if stack:
                stack.pop()
        elif op in SHOW_OPS:
            if op in (b"'", b'"'):
                move(0.0, -state["lead"])
            tm, fs = state["tm"], state["fs"]
            full = _mul(tm, cm if len(cm) == 6 else ident)
            mcid, art = context()
            shows.append(Show(
                ordinal=len(shows) + 1, op=op.decode(), text=_text_of(op, args),
                x=full[4], y=full[5],
                size=math.hypot(tm[0], tm[1]) * abs(fs) * math.hypot(cm[0], cm[1]),
                mcid=mcid, artifact=art, font=font["name"],
            ))

    page.extract_text(visitor_operand_before=visit)
    return shows


def render(page, keep) -> str:
    """pypdf's text of the page with every text-showing operand not in `keep`
    (a set of ordinals) blanked. Ordinals count the same operators `read_page`
    does, so a set chosen from `read_page` addresses the same operands here."""
    from pypdf.generic import ArrayObject  # not at module level: the gateway imports this without pypdf

    ordinal = 0

    def blank(op, args):
        if op == b"TJ":
            args[0] = ArrayObject()
        elif op == b'"':
            args[2] = b""
        else:
            args[0] = b""

    def strip(op, args, cm, tm):
        nonlocal ordinal
        if op in SHOW_OPS:
            ordinal += 1
            if ordinal not in keep:
                blank(op, args)

    ops = _operations(page)
    if ops is None:
        return page.extract_text(visitor_operand_before=strip)
    # Replay the page's parsed stream (operand lists copied: `blank` edits them in place)
    # through pypdf's own extractor, so the text is exactly what a fresh parse would give.
    from pypdf.generic import ContentStream, NameObject

    replay = ContentStream(None, page.pdf)
    replay.operations = [(list(args), op) for args, op in ops]
    key = NameObject("/Contents")
    original = dict.__getitem__(page, key)
    dict.__setitem__(page, key, replay)
    try:
        return page.extract_text(visitor_operand_before=strip)
    finally:
        dict.__setitem__(page, key, original)


def _operations(page):
    """The page's parsed content stream, parsed once and kept on the page object (so it is
    freed with the document). None when the page has no readable /Contents: `render` then
    takes pypdf's own path, which handles that case."""
    cached = page.__dict__.get("_lex_operations", False)
    if cached is not False:
        return cached
    from pypdf.generic import ContentStream

    try:
        ops = ContentStream(page["/Contents"].get_object(), page.pdf, "bytes").operations
    except (AttributeError, KeyError):
        ops = None
    page._lex_operations = ops
    return ops
