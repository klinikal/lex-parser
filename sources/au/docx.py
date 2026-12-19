"""Read a Federal Register .docx with the standard library only.

A .docx is a zip of XML parts. This module reads `word/document.xml` into an
ordered list of blocks (paragraphs and tables) and resolves two things the
walkers must not guess:

* the paragraph STYLE (`w:pStyle`), which is semantic for legislation drafted
  by the Office of Parliamentary Counsel (ActHead5, subsection, paragraph,
  Definition, ...), and
* AUTOMATIC NUMBERING (`w:numPr`, from the paragraph or via its style and
  `word/styles.xml`, counted from `word/numbering.xml`). OPC text types its
  numbers ("(1)", "(a)"); APRA prudential standards do not, so "18." and
  "(a)" exist only as list numbering and are computed here.

Text extraction rules (all counted by nothing, all fixed, so both sides of the
gate use the same ones): `w:t` text verbatim, `w:tab` -> "\\t", `w:br` ->
" ", `w:noBreakHyphen` -> "-", `w:softHyphen` -> "". Deleted tracked text
(`w:delText`) is not `w:t` and is not read. Non-breaking spaces are turned
into plain spaces by `norm()` only when comparing or emitting.
"""

import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_WS = re.compile(r"\s+")


def norm(text: str) -> str:
    """Whitespace-normalised text: nbsp and runs of space/tab collapse to one space."""
    return _WS.sub(" ", text.replace("\xa0", " ")).strip()


@dataclass
class Para:
    index: int  # position among all paragraphs, in document order
    style: str | None
    text: str
    number: str | None = None  # rendered automatic number, e.g. "18." or "(a)"
    ilvl: int | None = None  # its list level (0 = outermost)
    outline: int | None = None  # effective outline level (0 = top heading), if any
    runs: list = field(default_factory=list)  # [(text, emphasised)]
    in_table: bool = False
    # one entry per w:drawing / w:object / w:pict in the paragraph, in order: its alt text ("" if it has none)
    drawings: list = field(default_factory=list)
    # the text of the underlined runs, in order. An endnote's underlined entry is an amendment that has not
    # yet commenced ("its effect is not shown in the text"); nothing else reads it.
    underlined: list = field(default_factory=list)

    @property
    def emphasis_spans(self) -> list[str]:
        """The emphasised (bold or italic) spans in order. A space printed between two emphasised runs
        ("notified" " " "foreign passport fund") does not end the span: the source splits one term there."""
        spans, cur, gap = [], None, ""
        for text, emphasised in self.runs:
            if emphasised:
                cur = (cur + gap + text) if cur is not None else text
                gap = ""
            elif cur is not None and not text.strip():
                gap += text
            else:
                if cur is not None:
                    spans.append(cur)
                cur, gap = None, ""
        if cur is not None:
            spans.append(cur)
        return spans

    @property
    def lead_emphasis(self) -> str:
        """Text of the leading emphasised (bold or italic) run(s): a defined term ("" if the paragraph
        starts with plain text)."""
        spans = self.emphasis_spans
        if not spans:
            return ""
        before = ""
        for text, emphasised in self.runs:
            if emphasised:
                break
            before += text
        return spans[0] if not before.strip() else ""


@dataclass
class Table:
    rows: list  # rows -> cells -> [Para]
    # rows -> cells -> (first grid column, columns spanned); None when every cell is one column wide
    grid: list | None = None
    width: int = 0


@dataclass
class Docx:
    blocks: list  # Para | Table, body order
    footnote_count: int = 0

    def paragraphs(self):
        for block in self.blocks:
            if isinstance(block, Para):
                yield block
            else:
                for row in block.rows:
                    for cell in row:
                        yield from cell


def total_drawings(doc: Docx) -> int:
    return sum(len(p.drawings) for p in doc.paragraphs())


def body_formulas(blocks) -> list:
    """Alt text of every drawing in these body blocks that the walker serves as a formula note.

    A drawing with alt text is a displayed formula (Word keeps the formula as an image and its words as the
    alt text); Header and contents paragraphs are never served, so their drawings are not formulas. Every
    other drawing is counted in `graphics_omitted`, never dropped silently.
    """
    out = []
    for b in blocks:
        paras = [b] if isinstance(b, Para) else [p for row in b.rows for cell in row for p in cell]
        for p in paras:
            if isinstance(b, Para) and (p.style == "Header" or (p.style or "").startswith("TOC")):
                continue
            out.extend(alt for alt in p.drawings if alt)
    return out


# ---- numbering -----------------------------------------------------------

def _roman(n: int, upper: bool) -> str:
    out = ""
    for value, sym in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
                       (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out += sym
            n -= value
    return out.upper() if upper else out


def _letter(n: int, upper: bool) -> str:
    # Word repeats the letter: 27 -> "aa", 28 -> "bb".
    base = chr(ord("a") + (n - 1) % 26) * ((n - 1) // 26 + 1)
    return base.upper() if upper else base


def format_number(n: int, fmt: str) -> str:
    if fmt == "decimal":
        return str(n)
    if fmt == "decimalZero":
        return f"{n:02d}"
    if fmt == "lowerLetter":
        return _letter(n, False)
    if fmt == "upperLetter":
        return _letter(n, True)
    if fmt == "lowerRoman":
        return _roman(n, False)
    if fmt == "upperRoman":
        return _roman(n, True)
    if fmt == "bullet":
        return "•"
    if fmt == "none":
        return ""
    raise NotImplementedError(f"numbering format {fmt!r} is not handled")


def _val(element, name="val"):
    return None if element is None else element.get(W + name)


class Numbering:
    """Counts list numbers the way Word renders them (the cases legislation uses)."""

    def __init__(self, numbering_xml: bytes | None, styles_xml: bytes | None):
        self.abstract: dict[str, dict[int, dict]] = {}
        self.nums: dict[str, dict] = {}
        self.styles: dict[str, dict] = {}
        self.counters: dict = {}
        if numbering_xml:
            self._read_numbering(ET.fromstring(numbering_xml))
        if styles_xml:
            self._read_styles(ET.fromstring(styles_xml))

    def _levels(self, element):
        levels = {}
        for lvl in element.findall(W + "lvl"):
            ilvl = int(lvl.get(W + "ilvl"))
            levels[ilvl] = {
                "start": int(_val(lvl.find(W + "start")) or 1),
                "fmt": _val(lvl.find(W + "numFmt")) or "decimal",
                "text": _val(lvl.find(W + "lvlText")) or "",
                "pstyle": _val(lvl.find(W + "pStyle")),
            }
        return levels

    def _read_numbering(self, root):
        for a in root.findall(W + "abstractNum"):
            self.abstract[a.get(W + "abstractNumId")] = self._levels(a)
        for n in root.findall(W + "num"):
            overrides, replaced = {}, {}
            for o in n.findall(W + "lvlOverride"):
                ilvl = int(o.get(W + "ilvl"))
                start = o.find(W + "startOverride")
                if start is not None:
                    overrides[ilvl] = int(start.get(W + "val"))
                if o.find(W + "lvl") is not None:
                    replaced.update(self._levels(o))
            self.nums[n.get(W + "numId")] = {
                "abstract": _val(n.find(W + "abstractNumId")),
                "overrides": overrides,
                "replaced": replaced,
            }

    def _read_styles(self, root):
        for s in root.findall(W + "style"):
            sid = s.get(W + "styleId")
            ppr = s.find(W + "pPr")
            info = {"based": _val(s.find(W + "basedOn")), "num": None, "ilvl": None, "outline": None}
            if ppr is not None:
                num = ppr.find(W + "numPr")
                if num is not None:
                    info["num"] = _val(num.find(W + "numId"))
                    ilvl = _val(num.find(W + "ilvl"))
                    info["ilvl"] = int(ilvl) if ilvl is not None else None
                outline = _val(ppr.find(W + "outlineLvl"))
                info["outline"] = int(outline) if outline is not None else None
            self.styles[sid] = info

    def style_attr(self, style, key):
        seen = set()
        while style and style not in seen:
            seen.add(style)
            info = self.styles.get(style)
            if info is None:
                return None
            if info[key] is not None:
                return info[key]
            style = info["based"]
        return None

    def outline_for_style(self, style):
        if style is None:
            return None
        found = self.style_attr(style, "outline")
        if found is None and style.startswith("Heading") and style[7:].isdigit():
            return int(style[7:]) - 1
        return found

    def _level(self, num_id, ilvl):
        num = self.nums[num_id]
        if ilvl in num["replaced"]:
            return num["replaced"][ilvl]
        return self.abstract[num["abstract"]][ilvl]

    def number_for(self, style, ppr) -> tuple[str, int] | None:
        """(rendered list number, list level) of a paragraph, advancing the counters."""
        num_id = ilvl = None
        if ppr is not None:
            num = ppr.find(W + "numPr")
            if num is not None:
                num_id = _val(num.find(W + "numId"))
                lv = _val(num.find(W + "ilvl"))
                ilvl = int(lv) if lv is not None else None
        if num_id is None:
            num_id = self.style_attr(style, "num")
        if ilvl is None:
            ilvl = self.style_attr(style, "ilvl")
        if num_id is None or num_id == "0" or num_id not in self.nums:
            return None
        ilvl = ilvl or 0
        info = self.nums[num_id]
        if info["abstract"] not in self.abstract:
            return None
        key = num_id if (info["overrides"] or info["replaced"]) else ("abs", info["abstract"])
        counter = self.counters.setdefault(key, {})
        level = self._level(num_id, ilvl)
        if counter.get(ilvl) is None:
            counter[ilvl] = info["overrides"].get(ilvl, level["start"])
        else:
            counter[ilvl] += 1
        for deeper in [k for k in counter if k > ilvl]:
            counter[deeper] = None
        text = level["text"]

        def sub(match):
            at = int(match.group(1)) - 1
            lv = self._level(num_id, at)
            value = counter.get(at)
            if value is None:
                value = info["overrides"].get(at, lv["start"])
            return format_number(value, lv["fmt"])

        return (re.sub(r"%(\d)", sub, text) if level["fmt"] != "bullet" else "•"), ilvl


# ---- reading -------------------------------------------------------------

def _is_on(element) -> bool:
    return element is not None and element.get(W + "val") not in ("0", "false", "off")


# Private-use glyphs of the Symbol/Webdings fonts, by (font, code), mapped to what the font draws.
# The source has them as w:sym or as U+F0xx in a w:t; leaving them would put a private-use character in
# served text (and, for U+F0BE, glue two words together), so an unknown one fails loudly.
_SYMBOL_FONTS = {
    ("symbol", 0xB7): "\u2022",  # bullet
    ("symbol", 0xAE): "\u2192",  # right arrow
    ("symbol", 0xBE): " ",  # a spacer between words
    ("webdings", 0x63): "\u2610",  # check box
}


def _symbol(font, code, where):
    try:
        return _SYMBOL_FONTS[((font or "symbol").lower(), code & 0xFF)]
    except KeyError:
        raise NotImplementedError(f"symbol glyph {font!r} U+{code:04X} in {where!r} has no declared meaning") from None


def _with_symbols(text, font):
    if not any("\ue000" <= ch <= "\uf8ff" for ch in text):
        return text
    return "".join(_symbol(font, ord(ch), text) if "\ue000" <= ch <= "\uf8ff" else ch for ch in text)


def _alt_text(item):
    for el in item.iter():
        if el.tag.endswith("}docPr") and el.get("descr"):
            return norm(el.get("descr"))
    return ""


def _paragraph_parts(p, drawings=None, underlined=None):
    """(text, runs) of one w:p in document order; runs are (text, emphasised)."""
    pairs = []

    def collect(node):
        for child in node:
            tag = child.tag
            if tag == W + "del":
                continue
            if tag == W + "r":
                rpr = child.find(W + "rPr")
                emph = rpr is not None and (_is_on(rpr.find(W + "b")) or _is_on(rpr.find(W + "i")))
                fonts = rpr.find(W + "rFonts") if rpr is not None else None
                font = fonts.get(W + "ascii") if fonts is not None else None
                chunk = []
                for item in child:
                    if item.tag == W + "t":
                        chunk.append(_with_symbols(item.text or "", font))
                    elif item.tag == W + "sym":
                        chunk.append(_symbol(item.get(W + "font"), int(item.get(W + "char"), 16), "w:sym"))
                    elif item.tag == W + "tab":
                        chunk.append("\t")
                    elif item.tag == W + "br":
                        chunk.append(" ")
                    elif item.tag == W + "noBreakHyphen":
                        chunk.append("-")
                    elif item.tag in (W + "drawing", W + "pict", W + "object"):
                        if any(True for _ in item.iter(W + "t")):
                            raise NotImplementedError("a drawing/text box carrying text is not handled")
                        if drawings is not None:
                            drawings.append(_alt_text(item))
                if chunk:
                    pairs.append(("".join(chunk), emph))
                    u = rpr.find(W + "u") if rpr is not None else None
                    if underlined is not None and u is not None and u.get(W + "val") not in ("none", "0", "false"):
                        underlined.append("".join(chunk))
            elif tag in (W + "hyperlink", W + "ins", W + "smartTag", W + "fldSimple", W + "sdt", W + "sdtContent"):
                collect(child)

    collect(p)
    merged = []
    for text, emph in pairs:
        if merged and merged[-1][1] == emph:
            merged[-1] = (merged[-1][0] + text, emph)
        else:
            merged.append((text, emph))
    return "".join(t for t, _ in merged), merged


def read(path) -> Docx:
    with zipfile.ZipFile(path) as z:
        document = z.read("word/document.xml")
        names = set(z.namelist())
        numbering = z.read("word/numbering.xml") if "word/numbering.xml" in names else None
        styles = z.read("word/styles.xml") if "word/styles.xml" in names else None
        footnotes = z.read("word/footnotes.xml") if "word/footnotes.xml" in names else None
    numbering_engine = Numbering(numbering, styles)
    root = ET.fromstring(document)
    body = root.find(W + "body")
    counter = [0]

    def make_para(p, in_table):
        ppr = p.find(W + "pPr")
        style = _val(ppr.find(W + "pStyle")) if ppr is not None else None
        drawings = []
        underlined = []
        text, runs = _paragraph_parts(p, drawings, underlined)
        numbered = numbering_engine.number_for(style, ppr)
        number, ilvl = numbered if numbered else (None, None)
        outline = None
        if ppr is not None and ppr.find(W + "outlineLvl") is not None:
            outline = int(_val(ppr.find(W + "outlineLvl")))
        elif number is None:
            outline = numbering_engine.outline_for_style(style)
        para = Para(counter[0], style, text, number, ilvl, outline, runs, in_table, drawings, underlined)
        counter[0] += 1
        return para

    def table(tbl):
        rows, grid, spanned, width = [], [], False, 0
        for tr in tbl.findall(W + "tr"):
            cells, places, col = [], [], 0
            trpr = tr.find(W + "trPr")
            before = trpr.find(W + "gridBefore") if trpr is not None else None
            if before is not None:
                col = int(_val(before) or 0)
                spanned = spanned or col > 0
            for tc in tr.findall(W + "tc"):
                tcpr = tc.find(W + "tcPr")
                span = int(_val(tcpr.find(W + "gridSpan")) or 1) if tcpr is not None and tcpr.find(W + "gridSpan") is not None else 1
                cells.append([make_para(p, True) for p in tc.findall(W + "p")])
                places.append((col, span))
                spanned = spanned or span > 1
                col += span
            width = max(width, col)
            rows.append(cells)
            grid.append(places)
        return Table(rows, grid if spanned else None, width)

    def blocks(node):
        for child in node:
            if child.tag == W + "p":
                yield make_para(child, False)
            elif child.tag == W + "tbl":
                yield table(child)
            elif child.tag == W + "sdt":
                content = child.find(W + "sdtContent")
                if content is not None:
                    yield from blocks(content)

    out = list(blocks(body))
    footnote_count = 0
    if footnotes:
        for fn in ET.fromstring(footnotes).findall(W + "footnote"):
            if fn.get(W + "type") in (None, "normal"):
                footnote_count += 1
    return Docx(out, footnote_count)
