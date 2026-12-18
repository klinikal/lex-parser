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
from sources.ie.levels import Item, build, classify_quotes
from sources.ie.text import squash, tidy, tokens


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


# --------------------------------------------------------------------------- structure

_MAKING_RE = re.compile(r"in exercise of the powers?|hereby makes?|makes? the following|make the following", re.I)
_NOTICE_RE = re.compile(r"^Notice of the making|Iris Oifigi", re.I)
_TITLE_LINE_RE = re.compile(r"^S\.I\. No\. \d+ of \d{4}$", re.I)
_PART_RE = re.compile(r"^part\s+(\d+[A-Z]{0,3})$", re.I)
_CHAPTER_RE = re.compile(r"^chapter\s+(\d+[A-Z]{0,3})$", re.I)
_SCHEDULE_RE = re.compile(r"^schedule(?:\s+(\d+[A-Z]{0,3}))?$", re.I)
_REG_RE = re.compile(r"^(\d+)([A-Z]{0,3})\.\s*(?=\S)")
_SIGNED_RE = re.compile(r"^(?:GIVEN under|Signed (?:for and )?on behalf of|I,? .{3,80} (?:Minister|Governor).{0,40}hereby)", re.I)
_EXPLANATORY_RE = re.compile(r"^EXPLANATORY (NOTE|MEMORANDUM)", re.I)
_REF_LINE_RE = re.compile(r"^Regulations?\s+\d", re.I)
_CONTENTS_ENTRY_RE = re.compile(r"^(\d+[A-Z]{0,3})\.?\s*(?:\|\s*)?(\S.*)$")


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
            entries.append({"type": "regulation", "number": m.group(1), "title": tidy(m.group(2))})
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

    for b in body:
        t = b.text
        if not t:
            _claim(articles, annexes, state, b)
            continue
        centred = b.align == "center" and b.depth == 1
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
                annex = {"id": f"SCHED{number}", "number": number, "title": [], "blocks": [b.index], "parts": [], "label": f"Schedule {number}".strip()}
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
            _schedule_block(state, annexes, b, centred)
            continue
        close_heading()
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
                title_blocks = pending_title
                pending_title = []
                article = {"number": f"{number}{suffix}", "title": " ".join(x.text for x in title_blocks),
                           "blocks": [x.index for x in title_blocks] + [b.index],
                           "items": [Item(text=t[m.end():], indent=0.0)],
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


def _schedule_block(state, annexes, b, centred):
    annex = state["annex"]
    t = b.text
    part = _PART_RE.match(t) if centred else None
    sched = _SCHEDULE_RE.match(t) if centred else None
    if not sched:
        annex["blocks"].append(b.index)
    if sched:
        number = (sched.group(1) or "").upper()
        annex = {"id": f"SCHED{number}", "number": number, "title": [], "blocks": [b.index], "parts": [], "label": f"Schedule {number}".strip()}
        annexes.append(annex)
        state.update(annex=annex, annex_part=None)
        return
    if part:
        state["annex_part"] = {"title": [t], "label": part.group(0), "items": [], "open": True}
        annex["parts"].append(state["annex_part"])
        return
    current = state["annex_part"]
    # title lines: centred, plain, straight after the heading (before any item)
    if not annex["parts"] and not annex.get("started") and centred and not b.bold and not _REF_LINE_RE.match(t) and b.kind == "p":
        annex["title"].append(t)
        return
    if current is not None and current.get("open") and centred and not b.bold and not _REF_LINE_RE.match(t) and b.kind == "p":
        current["title"].append(t)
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
    counter = 0
    for part in annex["parts"]:
        title = " ".join(part["title"]) or None
        if part["label"] != annex["label"]:
            label = f"{printed}, {part['label'].title()}"
        else:
            label = printed
        node = AnnexPart(title=title, label=label)
        for block, text in part["items"]:
            counter += 1
            key = ""
            if block.kind == "p":
                m = re.match(r"^(?:([0-9]+[A-Z]{0,3})\.\s|\(([0-9]+[A-Z]{0,3}|[a-z]{1,4}|[A-Z]{1,4})\))", text)
                if m:
                    key = m.group(1) or m.group(2)
            item_label = f"{label}, paragraph {key}" if key else label
            node.items.append(Point(id=f"{annex['id']}-i{counter}", key=key, text=text, label=item_label))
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


def si_to_json(path) -> dict:
    from dataclasses import asdict

    from common.tagging import tag_usages
    from sources.ie.definitions import extract_definitions
    from sources.ie.export import source_name

    path = Path(path)
    name = source_name(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_blocks(extract_blocks(html))
    definitions = extract_definitions(parsed.articles, parsed.annexes)
    _, articles, annexes = tag_usages([], parsed.articles, parsed.annexes, definitions)
    return {
        "document": si_metadata(html, name["year"], name["number"]),
        "preliminary": parsed.preliminary,
        "contents": parsed.contents,
        "recitals": [],
        "articles": [asdict(a) for a in articles],
        "annexes": [asdict(a) for a in annexes],
        "definitions": [asdict(d) for d in definitions],
        "closing": parsed.closing,
        "explanatory_notes": parsed.explanatory,
        "structure": parsed.structure,
        "footnotes": parsed.footnotes,
        "parse_notes": {"warnings": parsed.warnings, "gaps": parsed.gaps, "tiling": parsed.tiling},
    }
