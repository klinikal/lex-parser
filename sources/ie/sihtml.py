"""Walker for Irish statutory instruments (eISB "as made" HTML).

eISB publishes S.I.s as HTML and PDF only (the XML URL is a 404). The HTML is one layout
table with one row per printed paragraph, inline styles and no ids: no element says "this is
regulation 5". Everything is recovered from the text:

    centred  "Part 1" / "PART 1"            -> a Part, its title is the next centred line(s)
    centred  "Chapter 2"                    -> a Chapter, same
    italic   "Citation and commencement"    -> the heading of the regulation that follows
    "12. (1) ..." (the next number in turn) -> regulation 12, subsection (1)
    "(2)", "(a)", "(i)"                     -> sources.ie.levels
    centred  "SCHEDULE 1" / "Schedule"      -> a Schedule (flat items; nested tables become rows)
    "GIVEN under my Official Seal" / "Signed for and on behalf of" -> the closing words
    centred  "EXPLANATORY NOTE"             -> the Explanatory Note, which is not law (kept apart)

A regulation number is accepted only as the next number in turn (12 then 13, or 12A after 12),
so a "3." that begins a quoted amending paragraph or a list is not mistaken for regulation 3.
The HTML's own contents list, where it has one, is read as an independent outline to check the
result against.

Every output unit records the run of source blocks it was made from (`parse_notes.tiling`), so the
gate can prove that no block was dropped, repeated or moved.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

from common.schema import Annex, AnnexPart, Article, Point
from sources.ie.levels import Item, build, classify_quotes, nest_schedule_items, schedule_key
from sources.ie.text import ORDINAL_RE as _ORDINAL_RE
from sources.ie.text import ordinal_suffix, squash, tidy, tokens


class Block:
    __slots__ = ("index", "kind", "depth", "align", "indent", "margin", "text", "italic", "bold",
                 "footnote_refs", "fn_def", "ref_at")

    def __init__(self):
        self.index = 0
        self.kind = "p"          # "p" | "row"
        self.depth = 1           # table nesting: 1 is the layout table
        self.align = ""
        self.indent = False
        self.margin = 0.0
        self.text = ""
        self.italic = False      # every letter is italic
        self.bold = False
        self.footnote_refs = []  # [(marker, anchor number)]
        self.fn_def = None       # anchor number, for a footnote definition
        self.ref_at = []         # squashed-character offset of each footnote reference in the text


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.on = False
        self.depth = 0
        self.blocks: list[Block] = []
        self._runs = None      # [[text, italic, bold, is_sup]]
        self._style = ""
        self._refs = []
        self._ref_at = []
        self._fn_def = None
        self._i = self._b = 0
        self._in_sup = False
        self._row = None       # list of cell texts while inside a nested-table row
        self._cell = None      # list of paragraph texts

    # --- tag handling -------------------------------------------------
    def handle_comment(self, data):
        if "End Content" in data:
            self.on = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div" and attrs.get("id") == "act":
            self.on = True
            return
        if not self.on:
            return
        if tag == "table":
            self._flush()
            self.depth += 1
        elif tag == "tr":
            self._flush()
            if self.depth >= 2:
                self._row = []
        elif tag == "td" and self.depth >= 2:
            self._cell = []
        elif tag == "p":
            self._flush()
            self._runs, self._style, self._refs, self._fn_def = [], attrs.get("style", ""), [], None
            self._ref_at = []
            self._i = self._b = 0
        elif tag == "br" and self._runs is not None:
            self._runs.append([" ", self._i, self._b, False])
        elif tag == "i":
            self._i += 1
        elif tag == "b":
            self._b += 1
        elif tag == "sup":
            self._in_sup = True
        elif tag == "a" and self._runs is not None and attrs.get("name"):
            name = attrs["name"]
            if name.startswith("ret_fn_"):
                # "<sup>2</sup><a name="ret_fn_1">": a footnote reference, not text.
                while self._runs and not self._runs[-1][0].strip():
                    self._runs.pop()
                if self._runs and self._runs[-1][3]:
                    marker = self._runs.pop()[0].strip()
                    self._refs.append((marker, int(name[7:])))
                    self._ref_at.append(len(squash("".join(r[0] for r in self._runs))))
            elif name.startswith("fn_"):
                self._fn_def = int(name[3:])

    def handle_endtag(self, tag):
        if not self.on:
            return
        if tag == "table":
            self._flush()
            self.depth -= 1
        elif tag == "i":
            self._i = max(0, self._i - 1)
        elif tag == "b":
            self._b = max(0, self._b - 1)
        elif tag == "sup":
            self._in_sup = False
        elif tag == "p":
            self._flush()
        elif tag == "td" and self._cell is not None:
            self._flush()
            if self._row is not None:
                self._row.append(tidy(" ".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self._flush()
            cells = [c for c in self._row if c]
            if cells:
                block = Block()
                block.kind, block.depth, block.text = "row", self.depth, " | ".join(cells)
                self._add(block)
            self._row = None

    def handle_data(self, data):
        if self.on and self._runs is not None:
            self._runs.append([data, self._i > 0, self._b > 0, self._in_sup])

    # --- emitting -----------------------------------------------------
    def _add(self, block):
        block.index = len(self.blocks)
        self.blocks.append(block)

    def _flush(self):
        runs, self._runs = self._runs, None
        if runs is None:
            return
        text = tidy("".join(r[0] for r in runs))
        if self._cell is not None:
            if text:
                self._cell.append(text)
            return
        block = Block()
        block.depth = self.depth
        style = self._style
        m = re.search(r"text-align:\s*(\w+)", style)
        block.align = m.group(1) if m else ""
        block.indent = "text-indent" in style
        m = re.search(r"margin-left:\s*([\d.]+)", style)
        block.margin = float(m.group(1)) if m else 0.0
        letters = [r for r in runs if re.search(r"[^\W\d_]", r[0])]
        block.italic = bool(letters) and all(r[1] for r in letters)
        block.bold = bool(letters) and all(r[2] for r in letters)
        block.text = text
        block.footnote_refs = self._refs
        block.ref_at = self._ref_at
        block.fn_def = self._fn_def
        self._add(block)


def extract_blocks(html: str) -> list[Block]:
    parser = _Extractor()
    parser.feed(html)
    parser.close()
    return parser.blocks


# --------------------------------------------------------------------------- source repairs
#
# eISB's HTML has typos of its own that its PDF (the typeset original) does not: a wrong ordinal
# suffix ("25st March" for "25th") and a letter that never made it into the HTML ("vis--vis" for
# "vis-\u00e0-vis"; the HTML has no entity for it). Both are repaired from the PDF, only where the
# PDF shows the corrected form, and every repair is recorded in parse_notes.source_repairs, so
# nothing is changed silently and the gate re-derives the same list.

_LOST_LETTER_RE = re.compile(r"\b([^\W\d_]{2,})--([^\W\d_]{2,})\b")
_MARKER_GLUE_RE = re.compile(r"(\((?:[a-z]{1,4}|[A-Z]{1,4}|\d+[A-Z]{0,3})\))(?=[A-Za-z]{2})")
_PUNCT_GLUE_RE = re.compile(r"(\S+?)([,;:])(?=[A-Za-z]{2})")
_HYPHEN_SPACE_RE = re.compile(r"\b([^\W\d_]{2,})- ([^\W\d_]{2,})\b")
# "companys internal": a word ending in s followed by a word, where the PDF has "company's internal"
_POSSESSIVE_RE = re.compile(r"\b([A-Za-z]{3,}s)(?= ([A-Za-z]{2,})\b)")
# "20working": digits glued to a word of four or more letters (ordinals are two letters)
_GLUED_NUMBER_RE = re.compile(r"\b(\d+)([a-z]{4,})\b")


def repair_blocks(blocks: list[Block], pdf_text: str | None) -> list[dict]:
    """Repair the blocks in place from the PDF text; returns what was changed, in block order."""
    if not pdf_text:
        return []
    pdf = re.sub(r"\s+", " ", pdf_text)
    possessives = {(m.group(1), m.group(2)) for m in re.finditer(r"\b([A-Za-z]{2,})['\u2019]s ([A-Za-z]{2,})\b", pdf)}
    repairs = []
    for block in blocks:
        def ordinal(m, block=block):
            n, suffix = int(m.group(1)), m.group(2)
            right = ordinal_suffix(n)
            if suffix == right or not re.search(rf"\b{n}\s?{right}\b", pdf):
                return m.group(0)
            repairs.append({"block": block.index, "rule": "ordinal", "was": m.group(0), "now": f"{n}{right}"})
            return f"{n}{right}"

        def lost(m, block=block):
            a, b = m.group(1), m.group(2)
            found = re.search(rf"\b{re.escape(a)}-([^\W\d_a-zA-Z])-{re.escape(b)}\b", pdf)
            if not found:
                return m.group(0)
            now = f"{a}-{found.group(1)}-{b}"
            repairs.append({"block": block.index, "rule": "lost_letter", "was": m.group(0), "now": now})
            return now

        def marker_glue(m, block=block):
            after = re.match(r"[A-Za-z]+", m.string[m.end():])
            if not after or f"{m.group(1)} {after.group(0)}" not in pdf:
                return m.group(0)
            repairs.append({"block": block.index, "rule": "marker_space", "was": f"{m.group(1)}{after.group(0)}", "now": f"{m.group(1)} {after.group(0)}"})
            return f"{m.group(1)} "

        def punct_glue(m, block=block):
            after = re.match(r"[A-Za-z]+", m.string[m.end():])
            if (
                not after or f"{m.group(1)}{m.group(2)} {after.group(0)}" not in pdf
                or f"{m.group(1)}{m.group(2)}{after.group(0)}" in pdf  # the PDF prints it joined too
            ):
                return m.group(0)
            repairs.append({"block": block.index, "rule": "punctuation_space", "was": f"{m.group(1)}{m.group(2)}{after.group(0)}", "now": f"{m.group(1)}{m.group(2)} {after.group(0)}"})
            return f"{m.group(1)}{m.group(2)} "

        def hyphen_space(m, block=block):
            if f"{m.group(1)}-{m.group(2)}" not in pdf.replace("\u2010", "-").replace("\u2011", "-"):
                return m.group(0)
            repairs.append({"block": block.index, "rule": "hyphen_space", "was": m.group(0), "now": f"{m.group(1)}-{m.group(2)}"})
            return f"{m.group(1)}-{m.group(2)}"

        def marker_case(text, block=block):
            """"(i)" printed where the PDF has "(I)" (S.I. 10/2023, regulations 8 and 78): the HTML
            lost the capital of a roman marker, which changes the nesting if left alone."""
            m = re.match(r"\((?:[ivxlcdm]+|[IVXLCDM]+)\)\s+", text)
            if not m:
                return text
            swapped = m.group(0).swapcase()
            follow = re.sub(r"\s+", " ", text[m.end():m.end() + 30])
            if follow and f"{swapped.strip()} {follow}" in pdf and f"{m.group(0).strip()} {follow}" not in pdf:
                repairs.append({"block": block.index, "rule": "marker_case", "was": m.group(0).strip(), "now": swapped.strip()})
                return swapped + text[m.end():]
            return text

        def stray_gt(text, block=block):
            """A ">" glued to the end of a word ("PART 4>", S.I. 375/2017) that the PDF does not print."""
            def drop(m):
                context = re.sub(r"\s+", " ", text[max(0, m.start() - 8):m.start()])
                if f"{context}>" in pdf:
                    return m.group(0)
                repairs.append({"block": block.index, "rule": "stray_gt", "was": text[max(0, m.start() - 12):m.end()], "now": context})
                return ""
            return re.sub(r"(?<=\w)>(?=\s|$)", drop, text)

        def possessive(m, block=block):
            """"companys internal" where the PDF prints "company's internal": the HTML lost the
            apostrophe (S.I. 375/2017, 391/2017). Needs the same two words in the PDF with the
            apostrophe, and the HTML's pair absent from the PDF."""
            word, nxt = m.group(1), m.group(2)
            if (word[:-1], nxt) not in possessives or f"{word} {nxt}" in pdf:
                return m.group(0)
            repairs.append({"block": block.index, "rule": "possessive_apostrophe", "was": f"{word} {nxt}", "now": f"{word[:-1]}\u2019s {nxt}"})
            return f"{word[:-1]}\u2019s"

        def glued_number(m, block=block):
            """"20working days" where the PDF prints "20 working days"."""
            num, word = m.group(1), m.group(2)
            if f"{num} {word}" not in pdf or f"{num}{word}" in pdf:
                return m.group(0)
            repairs.append({"block": block.index, "rule": "number_space", "was": m.group(0), "now": f"{num} {word}"})
            return f"{num} {word}"

        text = marker_case(stray_gt(block.text))
        text = _POSSESSIVE_RE.sub(possessive, text)
        text = _GLUED_NUMBER_RE.sub(glued_number, text)
        text = _ORDINAL_RE.sub(ordinal, text)
        text = _LOST_LETTER_RE.sub(lost, text)
        text = _HYPHEN_SPACE_RE.sub(hyphen_space, text)
        text = _MARKER_GLUE_RE.sub(marker_glue, text)
        block.text = _PUNCT_GLUE_RE.sub(punct_glue, text)
    return repairs


def restore_missing_headings(blocks: list[Block], pdf_text: str | None) -> list[dict]:
    """Put back a regulation heading the HTML left out ("Sanctions for contraventions" above
    regulation 119 of S.I. 375/2017) when the publisher's own contents list names it AND the PDF
    prints it directly above the regulation's number. The heading is inserted as an italic block
    (blocks are renumbered); returns what was inserted, in block order."""
    if not pdf_text:
        return []
    making_at = next(
        (b.index for b in blocks if b.depth == 1 and len(b.text) > 60 and _MAKING_RE.search(b.text) and b.fn_def is None), None
    )
    if making_at is None:
        return []
    listed = {}
    for b in blocks[:making_at]:
        m = _CONTENTS_ENTRY_RE.match(b.text)
        if m and (b.indent or b.align != "center" or b.depth == 2) and len(m.group(2)) > 3:
            listed.setdefault(m.group(1), tidy(m.group(2)))
    pdf = re.sub(r"[^a-z0-9]", "", re.sub(r"\s+", " ", pdf_text).lower())
    inserts = []
    # only the regulations proper, found the way the walker finds them: the next number in turn, outside
    # an amending quotation, before the first schedule (a schedule numbers its own paragraphs 1, 2, 3)
    end = next((b.index for b in blocks[making_at + 1:] if b.depth == 1 and b.align == "center" and _SCHEDULE_RE.match(b.text)), len(blocks))
    scan = [b for b in blocks[making_at + 1:end] if not (b.align == "center" and b.depth == 1)]
    flags = dict(zip((b.index for b in scan), classify_quotes(
        [Item(text=b.text, indent=b.margin + (0.5 if b.indent else 0.0)) for b in scan]
    )))
    prev_reg = None
    for pos in range(making_at + 1, end):
        b = blocks[pos]
        m = _REG_RE.match(b.text) if b.kind == "p" and b.depth == 1 else None
        if not m or not _follows(prev_reg, int(m.group(1)), m.group(2)) or (flags.get(b.index) and _is_quote_start(b.text)):
            continue
        prev_reg = (int(m.group(1)), m.group(2))
        number = f"{m.group(1)}{m.group(2)}"
        if number not in listed:
            continue
        title = listed[number]
        prev = next((x for x in reversed(blocks[making_at + 1:pos]) if x.text), None)
        if prev is None or (prev.italic and prev.align != "center") or squash(prev.text) == squash(title):
            continue  # the heading is there
        if re.sub(r"[^a-z0-9]", "", f"{title}{number}".lower()) in pdf:
            inserts.append((pos, title, number))
    for pos, title, number in reversed(inserts):
        block = Block()
        block.kind, block.depth, block.align, block.italic, block.text = "p", 1, "justify", True, title
        blocks.insert(pos, block)
    for n, b in enumerate(blocks):
        b.index = n
    return [
        {"block": pos + shift, "rule": "missing_heading", "was": "", "now": title, "regulation": number}
        for shift, (pos, title, number) in enumerate(inserts)
    ]


def split_declared_rows(blocks: list[Block], slug: str | None, pdf_text: str | None) -> list[dict]:
    """Split a table row the HTML merged into one (S.I. 10/2023 Schedule Part 4: two report rows in
    one set of cells). Only rows declared in sources.ie.source_defects, and only where the PDF
    prints every replacement row; returns what was split, in block order."""
    from sources.ie import source_defects

    if not pdf_text or not slug:
        return []
    pdf = re.sub(r"[^a-z0-9]", "", pdf_text.lower())
    done = []
    for defect in source_defects.defects_of(slug, "table_row_split"):
        at = next((b.index for b in blocks if b.kind == "row" and b.text == defect["was"]), None)
        if at is None:
            continue
        if not all(re.sub(r"[^a-z0-9]", "", row.lower()) in pdf for row in defect["rows"]):
            continue
        template = blocks[at]
        new = []
        for row in defect["rows"]:
            block = Block()
            for name in Block.__slots__:
                setattr(block, name, getattr(template, name))
            block.text = row
            new.append(block)
        blocks[at:at + 1] = new
        for n, b in enumerate(blocks):
            b.index = n
        done.append({"block": at, "rule": "table_row_split", "was": defect["was"], "now": defect["now"]})
    return done


def repair_split_headings(blocks: list[Block], pdf_text: str | None) -> list[dict]:
    """Put back the last word of a Part or Chapter title that the HTML printed at the head of the
    next regulation's heading ("Outsourcing, Record-keeping and Reporting" / "Requirements
    Outsourcing requirements", S.I. 10/2023 Chapter 3). Needs all three: the publisher's contents
    list names the Chapter with the word, names the regulation without it, and the PDF prints the
    two in that order."""
    if not pdf_text:
        return []
    making_at = next(
        (b.index for b in blocks if b.depth == 1 and len(b.text) > 60 and _MAKING_RE.search(b.text) and b.fn_def is None), None
    )
    if making_at is None:
        return []
    contents = _read_contents([b for b in blocks[:making_at] if b.text and not (_NOTICE_RE.search(b.text) or _TITLE_LINE_RE.match(b.text))])
    heads = {squash(e["title"]) for e in contents if e["type"] in ("part", "chapter") and e["title"]}
    regs = {squash(e["title"]) for e in contents if e["type"] == "regulation"}
    pdf = re.sub(r"[^a-z0-9]", "", pdf_text.lower())
    repairs = []
    for pos in range(making_at + 1, len(blocks) - 1):
        a, b = blocks[pos], blocks[pos + 1]
        if not (a.kind == "p" and a.depth == 1 and a.align == "center" and a.text and b.kind == "p" and b.depth == 1
                and b.italic and b.align != "center" and b.text):
            continue
        before = next((x for x in reversed(blocks[making_at + 1:pos]) if x.text), None)
        if before is None or not (_PART_RE.match(before.text) or _CHAPTER_RE.match(before.text)) or squash(a.text) in heads:
            continue
        words = b.text.split()
        for k in range(1, len(words)):
            head, rest = " ".join(words[:k]), " ".join(words[k:])
            if squash(f"{a.text} {head}") in heads and squash(rest) in regs and squash(a.text + head + rest) in pdf:
                repairs.append({"block": b.index, "rule": "heading_split", "was": f"{a.text} // {b.text}", "now": f"{a.text} {head} // {rest}"})
                a.text, b.text = f"{a.text} {head}", rest
                break
    return repairs


def read_blocks(html: str, pdf_text: str | None = None, slug: str | None = None):
    """(blocks, repairs): the instrument's blocks with the PDF-evidenced repairs applied."""
    blocks = extract_blocks(html)
    split = split_declared_rows(blocks, slug, pdf_text)
    repairs = repair_blocks(blocks, pdf_text)
    heading = repair_split_headings(blocks, pdf_text)
    return blocks, split + repairs + heading + restore_missing_headings(blocks, pdf_text)


def pdf_text_for(path, pdf_text=None):
    """The eISB PDF's text beside a cached HTML file, unless the caller supplies it."""
    if pdf_text is not None:
        return pdf_text
    pdf = Path(path).with_suffix(".pdf")
    if pdf.exists():
        from common.pdf_text import get_pdf_text

        return get_pdf_text(pdf)
    return None


# --------------------------------------------------------------------------- structure

_MAKING_RE = re.compile(r"in exercise of the powers?|hereby makes?|makes? the following|make the following", re.I)
_NOTICE_RE = re.compile(r"^Notice of the making|Iris Oifigi", re.I)
_TITLE_LINE_RE = re.compile(r"^S\.I\. No\. \d+ of \d{4}$", re.I)
_PART_RE = re.compile(r"^part\s+(\d+[A-Z]{0,3}|[IVXL]+)$", re.I)
_CHAPTER_RE = re.compile(r"^chapter\s+(\d+[A-Z]{0,3})$", re.I)
# "SCHEDULE", "Schedule 2", and the unnumbered "Schedule - Reporting Requirements" (title after a dash)
_SCHEDULE_RE = re.compile(r"^schedule(?:\s+(\d+[A-Z]{0,3}))?(?:\s*[\u2013\u2014-]\s*(\S.*))?$", re.I)
# the first cell of a schedule table row that numbers it: "13." or a code such as PR4, TCBPR12
_ROW_ITEM_RE = re.compile(r"^(\d+[A-Z]{0,3}\.|[A-Z]{2,8}\d+[A-Z]?)\s\|\s(.+)$", re.S)
_STRICT_SCHEDULE_RE = re.compile(r"^schedule\s+\d+[A-Z]{0,3}$", re.I)
# a part of a schedule: "PART 2", or "Schedule, Part 2" where the schedule is unnumbered
_SCHED_PART_RE = re.compile(r"^(?:schedule,\s*)?(part\s+(?:\d+[A-Z]{0,3}|[IVXL]+))$", re.I)
# "12. (1) ..."; some printed instruments drop the full stop ("76 (1) An investment firm ...", S.I.
# 10/2023, in the PDF as well), which is accepted only before a first subsection and only as the next
# number in turn (see _follows) and is listed in parse_notes.gaps
_REG_RE = re.compile(r"^(\d+)([A-Z]{0,3})(?:\.(?!\d)\s*|\s+(?=\(1\)))(?=\S)")
_SIGNED_RE = re.compile(r"^(?:GIVEN under|Signed (?:for and )?on behalf of|I,? .{3,80} (?:Minister|Governor).{0,40}hereby)", re.I)
_EXPLANATORY_RE = re.compile(r"^EXPLANATORY (NOTE|MEMORANDUM)", re.I)
_REF_LINE_RE = re.compile(r"^Regulations?\s+\d", re.I)
# a capital that is followed by a lower-case letter belongs to the title ("13Annual review": the
# publisher dropped the space), not to the number ("13A")
_CONTENTS_ENTRY_RE = re.compile(r"^(\d+(?:[A-Z]{1,3}(?![a-z]))?)\.?\s*(?:\|\s*)?(\S.*)$")


class Unit:
    """A run of source blocks that became one output unit."""

    def __init__(self, unit, start, end):
        self.unit, self.start, self.end = unit, start, end


class Parsed:
    def __init__(self):
        self.preliminary = ""
        self.contents = []
        self.articles: list[Article] = []
        self.annexes: list[Annex] = []
        self.structure = []
        self.closing = ""
        self.explanatory: list[str] = []
        self.footnotes = []
        self.tiling = []
        self.furniture = []
        self.warnings = []
        self.gaps = []
        self.legal = (0, 0)  # block range [start, end) of the instrument's own text


def _follows(prev, number, suffix) -> bool:
    if prev is None:
        return number == 1 and suffix == ""
    pn, ps = prev
    return (number == pn + 1 and suffix == "") or (number == pn and suffix > ps)


def _is_quote_start(text):
    return text.startswith("\u201c")


def parse_blocks(blocks: list[Block]) -> Parsed:
    out = Parsed()
    fn_defs = {b.fn_def: b for b in blocks if b.fn_def is not None}
    explanatory_at = next(
        (b.index for b in blocks if b.depth == 1 and b.fn_def is None and b.align == "center" and _EXPLANATORY_RE.match(b.text)),
        None,
    )
    end_of_text = len(blocks) if explanatory_at is None else explanatory_at
    law_end = end_of_text
    for b in blocks[:end_of_text]:
        if b.depth == 1 and _SIGNED_RE.match(b.text) and b.fn_def is None:
            law_end = b.index
            break
    making_at = next(
        (b.index for b in blocks if b.depth == 1 and len(b.text) > 60 and _MAKING_RE.search(b.text) and b.fn_def is None),
        None,
    )
    if making_at is None:
        raise NotImplementedError("no making clause found: the S.I. does not have the expected layout")

    # --- front matter: notice, title and the contents list
    front_text = []
    contents_blocks = []
    for b in blocks[:making_at]:
        if _NOTICE_RE.search(b.text) or _TITLE_LINE_RE.match(b.text) or _is_title_caps(b, blocks, making_at):
            front_text.append(b)
        else:
            contents_blocks.append(b)
    out.contents = _read_contents(contents_blocks)
    # the notice, title lines and making clause are the preliminary words, in source order
    pre_blocks = [b for b in blocks[:making_at + 1] if b in front_text or b.index == making_at]
    out.preliminary = " ".join(b.text for b in pre_blocks if b.text)
    first_pre = min((b.index for b in pre_blocks), default=making_at)
    out.legal = (first_pre, law_end)
    out.tiling.append({"unit": "preliminary", "blocks": [b.index for b in pre_blocks]})
    out.tiling.append({"unit": "contents", "blocks": [b.index for b in contents_blocks]})

    # --- body
    body = [b for b in blocks[making_at + 1:law_end]]
    _parse_body(out, body, blocks)

    # --- closing, explanatory note, footnotes
    closing_blocks = [b for b in blocks[law_end:end_of_text] if b.fn_def is None]
    out.closing = " ".join(b.text for b in closing_blocks if b.text)
    out.tiling.append({"unit": "closing", "blocks": [b.index for b in closing_blocks]})
    if explanatory_at is not None:
        note_blocks = [b for b in blocks[explanatory_at:] if b.fn_def is None]
        out.explanatory = [b.text for b in note_blocks if b.text]
        out.tiling.append({"unit": "explanatory_notes", "blocks": [b.index for b in note_blocks]})

    # footnotes, attached in the order they are referenced
    owner = "preliminary"
    refs = []
    for b in blocks:
        if b.fn_def is not None:
            continue
        unit = _owner_of(out, b.index)
        for marker, number in b.footnote_refs:
            refs.append((unit or owner, marker, number))
    for n, (unit, marker, number) in enumerate(refs, 1):
        d = fn_defs.get(number)
        text = d.text if d else ""
        text = re.sub(rf"^\s*{re.escape(marker)}\s*", "", text, count=1)
        out.footnotes.append({"id": f"{unit}-fn{n}", "marker": marker, "text": text, "provision": unit, "anchor": number})
    for number in sorted(set(fn_defs) - {r[2] for r in refs}):
        out.warnings.append(f"footnote definition {number} has no reference in the text")
    return out


def _is_title_caps(block, blocks, making_at):
    """The instrument's own title line ("EUROPEAN COMMUNITIES (ELECTRONIC MONEY) REGULATIONS 2011")
    printed centred under "S.I. No. N of Y"."""
    i = block.index
    if i == 0 or block.align != "center" or not block.text.isupper():
        return False
    return bool(_TITLE_LINE_RE.match(blocks[i - 1].text)) and block.text.endswith(tuple(str(y) for y in range(1900, 2100)))


def _read_contents(blocks):
    entries = []
    for b in blocks:
        t = b.text
        if not t or t.upper() in ("CONTENTS", "REGULATION", "REGULATIONS", "PAGE", "SECTION"):
            continue
        part, chapter, sched = _PART_RE.match(t), _CHAPTER_RE.match(t), _SCHEDULE_RE.match(t)
        if part:
            entries.append({"type": "part", "number": part.group(1).upper(), "title": ""})
        elif chapter:
            entries.append({"type": "chapter", "number": chapter.group(1).upper(), "title": ""})
        elif sched:
            entries.append({"type": "schedule", "number": (sched.group(1) or "").upper(), "title": ""})
        elif _CONTENTS_ENTRY_RE.match(t) and (b.indent or b.align != "center" or b.depth == 2):
            m = _CONTENTS_ENTRY_RE.match(t)
            # numbered lines after a schedule heading are that schedule's paragraphs, not regulations
            in_schedule = any(e["type"] == "schedule" for e in entries)
            entries.append({"type": "schedule_item" if in_schedule else "regulation", "number": m.group(1), "title": tidy(m.group(2))})
        elif entries and entries[-1]["type"] != "regulation" and not entries[-1]["title"]:
            entries[-1]["title"] = t
        elif entries and entries[-1]["type"] == "schedule" and entries[-1]["title"]:
            entries[-1]["title"] += " " + t
        else:
            entries.append({"type": "other", "number": "", "title": t})
    return entries


def _owner_of(out: Parsed, index: int):
    for tile in out.tiling:
        if index in tile["blocks"]:
            return tile["unit"]
    return None


def _parse_body(out: Parsed, body: list[Block], blocks):
    # which blocks sit inside an amending quotation (never a new regulation)
    candidates = [b for b in body if not (b.align == "center" and b.depth == 1)]
    flags = dict(zip((b.index for b in candidates), classify_quotes(
        [Item(text=b.text, indent=b.margin + (0.5 if b.indent else 0.0)) for b in candidates]
    )))

    state = {"mode": "body", "part": None, "chapter": None, "article": None, "annex": None, "annex_part": None}
    prev_reg = None
    pending_title = []   # italic heading blocks waiting for their regulation
    open_heading = None  # the Part/Chapter/Schedule that is still collecting title lines
    articles: list[dict] = []
    annexes: list[dict] = []

    def close_heading():
        nonlocal open_heading
        open_heading = None

    def next_text(pos):
        return next((x for x in body[pos + 1:] if x.text), None)

    for pos, b in enumerate(body):
        t = b.text
        if not t:
            _claim(articles, annexes, state, b)
            continue
        centred = b.align == "center" and b.depth == 1
        # a schedule heading is not always centred: S.I. 147/2024 prints "Schedule 1" justified and its
        # parts as bold "Part 1" lines. Exactly "Schedule <number>" (or, inside a schedule, a bold "Part <n>")
        # alone on a line, outside any quotation, is a heading wherever it is aligned.
        plain_heading = (
            not centred and b.kind == "p" and b.depth == 1 and not b.italic and not flags.get(b.index)
            and (_STRICT_SCHEDULE_RE.match(t) or (state["mode"] == "schedule" and b.bold and _SCHED_PART_RE.match(t)))
        )
        centred = centred or bool(plain_heading)
        if state["mode"] == "body" and centred:
            part, chapter, sched = _PART_RE.match(t), _CHAPTER_RE.match(t), _SCHEDULE_RE.match(t)
            if part or chapter:
                kind = "part" if part else "chapter"
                number = (part or chapter).group(1).upper()
                entry = {"type": kind, "number": number, "title": "", "blocks": [b.index], "sections": [],
                         "parent": state["part"]["id"] if (kind == "chapter" and state["part"]) else ""}
                entry["id"] = f"PART{number}" if kind == "part" else f"{entry['parent'] or 'PART0'}-CHAP{number}"
                if kind == "part":
                    state["part"], state["chapter"] = entry, None
                else:
                    state["chapter"] = entry
                out.structure.append(entry)
                open_heading = entry
                state["article"] = None
                pending_title = []
                continue
            if sched:
                number = (sched.group(1) or "").upper()
                annex = {"id": f"SCHED{number}", "number": number, "title": [sched.group(2)] if sched.group(2) else [],
                         "blocks": [b.index], "parts": [], "label": f"Schedule {number}".strip()}
                annexes.append(annex)
                state.update(mode="schedule", annex=annex, annex_part=None, article=None)
                open_heading = annex
                pending_title = []
                continue
            if open_heading is not None and "sections" in open_heading:
                open_heading["title"] = tidy(f"{open_heading['title']} {t}")
                open_heading["blocks"].append(b.index)
                continue
        if state["mode"] == "schedule":
            _schedule_block(state, annexes, b, centred, next_text(pos))
            continue
        if (
            state["mode"] == "body" and open_heading is not None and "sections" in open_heading
            and not open_heading["title"] and b.kind == "p" and b.italic and not centred and not _REG_RE.match(t)
        ):
            # a Part's or Chapter's title printed italic and un-centred (S.I. 375/2017 Part 11 Chapter 2):
            # it is followed by the italic heading of the first regulation
            nxt = next_text(pos)
            if nxt is not None and nxt.kind == "p" and nxt.italic and nxt.align != "center":
                open_heading["title"] = tidy(t)
                open_heading["blocks"].append(b.index)
                continue
        close_heading()
        following = next_text(pos)
        if (
            b.kind == "p" and not centred and not b.italic and _REF_LINE_RE.match(t)
            and following is not None and following.align == "center" and following.depth == 1
            and _SCHEDULE_RE.match(following.text)
        ):
            # "Regulations 79 to 81" printed above the SCHEDULE heading: the schedule's running
            # reference, not text of the regulation above it. Kept apart, named, and counted.
            out.furniture.append({"block": b.index, "class": "schedule_reference_line", "text": t})
            continue
        # an italic, un-numbered, un-centred line is the heading of the next regulation
        if b.italic and not centred and not _REG_RE.match(t) and b.kind == "p":
            pending_title.append(b)
            continue
        m = _REG_RE.match(t) if b.kind == "p" else None
        if m:
            number, suffix = int(m.group(1)), m.group(2)
            quoted = flags.get(b.index) and not _follows(prev_reg, number, suffix)
            if _follows(prev_reg, number, suffix) and not (flags.get(b.index) and _is_quote_start(t)):
                prev_reg = (number, suffix)
                if "." not in m.group(0):
                    out.gaps.append(f"Regulation {number}{suffix}: printed without a full stop after its number")
                title_blocks = pending_title
                pending_title = []
                article = {"number": f"{number}{suffix}", "title": " ".join(x.text for x in title_blocks),
                           "blocks": [x.index for x in title_blocks] + [b.index],
                           "items": [Item(text=t[m.end():], indent=b.margin + (0.5 if b.indent else 0.0))],
                           "part": state["part"], "chapter": state["chapter"]}
                articles.append(article)
                state["article"] = article
                for container in (state["chapter"], state["part"]):
                    if container is not None:
                        container["sections"].append(f"REG{article['number']}")
                        break
                continue
            if not quoted and not flags.get(b.index):
                out.warnings.append(f"line {t[:50]!r} looks like regulation {number}{suffix} but regulation "
                                    f"{_next_label(prev_reg)} was expected")
        # ordinary text
        if state["article"] is None:
            out.warnings.append(f"text before the first regulation: {t[:60]!r}")
            continue
        if pending_title:  # an italic line in the middle of a regulation: keep it as text, in place
            for x in pending_title:
                _add_item(state["article"], x)
            pending_title = []
        _add_item(state["article"], b)

    # leftovers
    if pending_title and state["article"] is not None:
        for x in pending_title:
            _add_item(state["article"], x)

    # --- assemble
    for a in articles:
        number = a["number"]
        art_id, label = f"REG{number}", f"Regulation {number}"
        paragraphs, extra, warnings, gaps = build(art_id, label, a["items"])
        out.articles.append(Article(
            type="regulation", number=number, id=art_id, title=a["title"], paragraphs=paragraphs,
            label=label, amendments=extra, ordinal=len(out.articles) + 1,
        ))
        out.warnings.extend(warnings)
        out.gaps.extend(gaps)
        out.tiling.append({"unit": art_id, "blocks": a["blocks"]})
    if out.furniture:
        out.tiling.append({"unit": "furniture", "blocks": [f["block"] for f in out.furniture]})
    for entry in out.structure:
        out.tiling.append({"unit": entry["id"], "blocks": entry["blocks"]})
    for annex in annexes:
        out.annexes.append(_annex(annex, out))
    out.structure = [{k: v for k, v in e.items() if k != "blocks"} for e in out.structure]


def _next_label(prev):
    return "1" if prev is None else f"{prev[0] + 1}"


def _add_item(article, block):
    article["blocks"].append(block.index)
    article["items"].append(Item(text=block.text, indent=block.margin + (0.5 if block.indent else 0.0), plain=block.kind == "row"))


def _claim(articles, annexes, state, block):
    """An empty block still belongs somewhere, so that tiling has no holes."""
    if state["mode"] == "schedule" and state["annex"] is not None:
        state["annex"]["blocks"].append(block.index)
    elif state["article"] is not None:
        state["article"]["blocks"].append(block.index)
    elif state["part"] is not None:
        state["part"]["blocks"].append(block.index)


def _schedule_block(state, annexes, b, centred, following=None):
    annex = state["annex"]
    t = b.text
    part = _SCHED_PART_RE.match(t) if centred else None
    sched = _SCHEDULE_RE.match(t) if centred else None
    if not sched:
        annex["blocks"].append(b.index)
    if sched:
        number = (sched.group(1) or "").upper()
        annex = {"id": f"SCHED{number}", "number": number, "title": [sched.group(2)] if sched.group(2) else [],
                 "blocks": [b.index], "parts": [], "label": f"Schedule {number}".strip()}
        annexes.append(annex)
        state.update(annex=annex, annex_part=None)
        return
    if part:
        refs = state.pop("pending_refs", [])
        state["annex_part"] = {"title": [t], "label": part.group(1), "items": [], "open": True, "refs": refs,
                                "bold": b.bold and b.align != "center"}
        annex["parts"].append(state["annex_part"])
        return
    if (
        b.kind == "p" and not centred and _REF_LINE_RE.match(t) and following is not None
        and following.align == "center" and following.depth == 1 and _SCHED_PART_RE.match(following.text)
    ):
        # "Regulation 80" printed above "PART 2": the reference that opens the NEXT part.
        state.setdefault("pending_refs", []).append(t)
        return
    if b.kind == "row" and following is not None:
        # a nested table's own structure (S.I. 147/2024 Schedules 1 and 1A): "Part 2 | Relevant
        # Investment Firms" opens a Part, and a one-cell caption above the "Column 1 | Column 2"
        # header row is the schedule's title
        cells = t.split(" | ")
        part_row = _SCHED_PART_RE.match(cells[0]) if len(cells) == 2 else None
        if part_row:
            refs = state.pop("pending_refs", [])
            state["annex_part"] = {"title": [cells[0], cells[1]], "label": part_row.group(1), "items": [], "open": False,
                                   "refs": refs, "bold": False}
            annex["parts"].append(state["annex_part"])
            annex["started"] = True
            return
        if len(cells) == 1 and following.kind == "row" and following.text.startswith("Column 1"):
            annex["title"].append(t)
            return
    current = state["annex_part"]
    # title lines: centred, plain, straight after the heading (before any item)
    if not annex["parts"] and not annex.get("started") and centred and not b.bold and not _REF_LINE_RE.match(t) and b.kind == "p":
        annex["title"].append(t)
        return
    if current is not None and current.get("open") and centred and not b.bold and not _REF_LINE_RE.match(t) and b.kind == "p":
        current["title"].append(t)
        return
    if current is not None and current.get("open") and current.get("bold") and b.bold and b.kind == "p" and not schedule_key(t):
        current["title"].append(t)  # the bold title lines under a bold "Part 2"
        return
    annex["started"] = True
    if current is None:
        current = {"title": [], "label": annex["label"], "items": [], "open": False}
        state["annex_part"] = current
        annex["parts"].append(current)
    current["open"] = False
    current["items"].append((b, t))


def _annex(annex, out) -> Annex:
    printed = annex["label"] or "Schedule"
    parts = []
    numbering = [0]
    ref_count = 0
    for part in annex["parts"]:
        title = " ".join(part["title"]) or None
        if part["label"] != annex["label"]:
            label = f"{printed}, {part['label'].title()}"
        else:
            label = printed
        node = AnnexPart(title=title, label=label)
        flat = []
        rows = 0
        for block, text in part["items"]:
            rows += block.kind == "row"
            key = schedule_key(text) if block.kind == "p" else ""
            row = _ROW_ITEM_RE.match(text) if block.kind == "row" else None
            if row:
                # a table row that opens with its own item number or code ("13. | PCF-28 ...", "PR4 | ...")
                point = Point(id="", key=row.group(1).rstrip("."), text=row.group(2), label=label)
                point.label = f"{label}, item {point.key}"
                flat.append(point)
                continue
            point = Point(id="", key=key, text=text, label=label)
            if block.kind == "row":
                point.label = f"{label}, row {rows}"  # a counted place, not a printed number
            flat.append(point)
        node.items = nest_schedule_items(flat, annex["id"], label, numbering)
        refs = []
        for ref in part.get("refs", []):
            ref_count += 1
            refs.append(Point(id=f"{annex['id']}-r{ref_count}", key="", text=ref, label=label))
        if refs:
            # the references print BEFORE the part heading, and are the first lines of the part
            node.items = refs + node.items
        parts.append(node)
    if not parts:
        parts = [AnnexPart(title=None, label=printed)]
    title = tidy(" ".join(annex["title"]))
    out.tiling.append({"unit": annex["id"], "blocks": annex["blocks"]})
    return Annex(type="schedule", roman=None, number=annex["number"], id=annex["id"], title=title, parts=parts, label=printed)


# --------------------------------------------------------------------------- document

_META_RE = re.compile(r"<meta\s+([^>]*?)/?>", re.I)
_ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')


def eli_meta(html: str) -> dict:
    """The ELI <meta> tags: {property: [values]} (content or resource)."""
    found: dict[str, list[str]] = {}
    for m in _META_RE.finditer(html):
        attrs = {k.lower(): v for k, v in _ATTR_RE.findall(m.group(1))}
        prop = attrs.get("property")
        if prop and prop.startswith("eli:"):
            value = attrs.get("content", attrs.get("resource", ""))
            if value not in found.setdefault(prop[4:], []):
                found[prop[4:]].append(value)
    return found


def _eli_tail(url: str) -> str:
    return re.sub(r"^https?://[^/]+/eli/", "", url)


def _page_title(html: str) -> str:
    """Older S.I.s carry no ELI tags: the page <title> reads "S.I. No. 183/2011 - Title."."""
    m = re.search(r"<title>\s*(.*?)\s*</title>", html, re.I | re.S)
    if not m:
        return ""
    title = tidy(m.group(1))
    return re.sub(r"^S\.I\. No\. \d+/\d{4}\s*-\s*", "", title).rstrip(".")


def si_metadata(html: str, year: str, number: str) -> dict:
    from sources.ie.export import LICENCE

    meta = eli_meta(html)
    first = lambda key: (meta.get(key) or [""])[0]
    return {
        "jurisdiction": "IE",
        "id": f"si/{year}/{number}",
        "title": tidy(first("title")) or _page_title(html),
        "type": "Statutory Instrument",
        "document_main_type": "SI",
        "number": number,
        "year": year,
        "made": first("date_document"),
        "version": "as_made",
        "updated_to": None,
        "authoritative": True,
        "language": "en",
        "source_url": f"https://www.irishstatutebook.ie/eli/{year}/si/{number}/made/en/html",
        "pdf_url": f"https://www.irishstatutebook.ie/eli/{year}/si/{number}/made/en/pdf",
        "source_format": "html",
        "based_on": [_eli_tail(u) for u in meta.get("based_on", [])],
        "transposes": list(meta.get("transposes", [])),
        "changes": [_eli_tail(u) for u in meta.get("changes", [])],
        "licence": LICENCE,
        "notice": (
            "Statutory Instruments are published by the Irish Statute Book only as made. They are not "
            "consolidated here: later amendments are not applied (see the changes list and the "
            "Law Reform Commission's revised legislation, where it exists)."
        ),
    }


def si_to_json(path, pdf_text=None) -> dict:
    from dataclasses import asdict

    from common.tagging import tag_usages
    from sources.ie.definitions import extract_definitions
    from sources.ie.export import source_name

    path = Path(path)
    name = source_name(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    blocks, repairs = read_blocks(html, pdf_text_for(path, pdf_text), f"si-{name['year']}-{name['number']}")
    parsed = parse_blocks(blocks)
    definitions = extract_definitions(parsed.articles, parsed.annexes)
    _, articles, annexes = tag_usages([], parsed.articles, parsed.annexes, definitions)
    from sources.ie.commencement import apply_explicit_commencements

    article_data = [asdict(a) for a in articles]
    apply_explicit_commencements(article_data)
    return {
        "document": si_metadata(html, name["year"], name["number"]),
        "preliminary": parsed.preliminary,
        "contents": parsed.contents,
        "recitals": [],
        "articles": article_data,
        "annexes": [asdict(a) for a in annexes],
        "definitions": [asdict(d) for d in definitions],
        "closing": parsed.closing,
        "explanatory_notes": parsed.explanatory,
        "structure": parsed.structure,
        "footnotes": parsed.footnotes,
        "parse_notes": {
            "warnings": parsed.warnings, "gaps": parsed.gaps, "tiling": parsed.tiling,
            **({"source_repairs": repairs} if repairs else {}),
            **({"furniture": parsed.furniture} if parsed.furniture else {}),
        },
    }
