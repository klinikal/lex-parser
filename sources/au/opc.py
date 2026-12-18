"""Walker for Acts and instruments drafted by the Office of Parliamentary Counsel.

The .docx paragraph styles are semantic (ActHead1-5, subsection, paragraph,
paragraphsub, Definition, SubsectionHead, notetext, Penalty, SO*, TOC*), so
this is a style-keyed walk, the closest analogue of sources/uk/clml.py.

Region split (by style, never by position):

  front matter  everything before the first ActHead (cover, "About this
                compilation", contents). Its text is kept in `preliminary`;
                TOC1-5 paragraphs are the document's own outline and are
                consumed by the TOC check, not served.
  body          first ActHead .. first ENotesHeading1
  endnotes      ENotesHeading1 onwards (parsed by sources/au/endnotes.py)

Hierarchy comes from the heading's own words ("Part 3", "Division 2",
"Schedule 1"), not from the ActHead digit, because the digit means different
things in different drafting conventions. ActHead5 is always a provision.

Units:
  Article           one ActHead5 provision (section / rule / regulation)
    Paragraph       one `subsection` (unnumbered when printed "\\t\\t...")
      Point         `paragraph` (a), `paragraphsub` (i), ... ; Definition entries
  Annex             one Schedule (also Appendix / Attachment)
    AnnexPart       one ActHead5 item of the schedule, or a single unnamed part
      Point         the item's subsections, with their own sub_points

Anything the walker does not recognise raises NotImplementedError naming the
style and the nearest heading; it never drops it.
"""

import re
from dataclasses import dataclass, field

from sources.au.docx import Docx, Para, Table, norm
from sources.au.model import AuAnnex, AuAnnexPart, AuArticle, AuParagraph, AuPoint, Note

_LEVEL = {"subsection": 0, "paragraph": 1, "paragraphsub": 2, "paragraphsubsub": 3, "paragraphsubsubsub": 4,
          "paragraphsub-sub": 3, "Paragraphsub-sub-sub": 4}
_NOTE_STYLES = {"notetext", "notemargin", "noteToPara", "NoteToSubpara", "Note", "TLPnoteright", "SOTextNote"}
_NOTE_CONT = {"notepara", "TLPNotebullet"}
# Unnumbered running text (schedule items, quoted amendment text, form text): kept in order as text units.
_TEXT_STYLES = {
    None, "Body", "Item", "Subitem", "SingleParagraph", "P1", "R1", "R2", "Specials", "Speciald", "Specialih",
    "Specialaat", "ItemHead", "Formula", "Formheading3", "form1", "form2", "form3",
}
_TABLE_STYLES = {"Tabletext", "Tablea", "Tablei", "TableHeading", "TableHeadi", "Tablei2"}
# Simplified outlines: SO* from 2012-ish drafting, Box* in older compilations of the same Acts.
_SO_STYLES = {"SOText", "SOText2", "SOHeadItalic", "SOBullet", "SOPara", "BoxText", "BoxList", "BoxPara"}
_SO_SUB = {"SOPara", "BoxPara"}
_FORM_STYLES = {"FreeForm"}
_MARK = re.compile(r"^[ \t“‘\"]*\(([0-9A-Za-z]+)\)\t")
_HEAD = re.compile(
    r"^(?P<type>Chapter|Part|Division|Subdivision|Form|Schedule|Appendix|Attachment|Annex)\s+"
    r"(?P<number>[0-9A-Za-z.\-]+)(?:\s*[—–]\s*(?P<title>.*))?$"
)
_RANK = {"Chapter": 1, "Part": 2, "Division": 3, "Subdivision": 4, "Form": 5}
_ANNEX_TYPES = {"Schedule", "Appendix", "Attachment", "Annex"}
_NUMBER = re.compile(r"^(\d+(?:[A-Z]{1,6}\d+)?[A-Z]{0,6}(?:[-.]\d+[A-Z]{0,6})*)\s+(.*)$")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"


def split_marker(text: str) -> tuple[str | None, str]:
    m = _MARK.match(text)
    if m:
        return m.group(1), norm(text[m.end():])
    return None, norm(text.lstrip("\t"))


@dataclass
class Node:
    level: float
    key: str
    text: str
    kind: str = "operative"
    term: str = ""
    heading: str = ""
    trailing: str = ""
    children: list = field(default_factory=list)
    notes: list = field(default_factory=list)


@dataclass
class Group:
    """Provision-bearing body of an Article or one schedule part."""

    top: list = field(default_factory=list)  # level-0 Nodes
    notes: list = field(default_factory=list)  # attached to the unit itself
    stack: list = field(default_factory=list)
    pending_heading: str = ""
    pending_flush: str = ""  # subsection2 text waiting to learn where it belongs
    table_buffer: list = field(default_factory=list)  # standalone Table* paragraphs
    form_buffer: list = field(default_factory=list)


@dataclass
class Parsed:
    articles: list
    annexes: list
    outline: list
    preliminary: list
    stats: dict
    toc: list  # [(number, title)] from TOC5
    heads: list  # [(number, title)] of every ActHead5, in order, from the source


def unit_noun(doc_collection: str | None, texts: list[str]) -> str:
    """section / rule / regulation / clause: what this instrument calls its provisions."""
    if doc_collection == "Act":
        return "section"
    blob = " ".join(texts)
    counts = {n: len(re.findall(rf"\bthis {n}\b", blob, re.I)) for n in ("section", "rule", "regulation", "clause")}
    best = max(counts, key=lambda n: (counts[n], n == "section"))
    return best if counts[best] >= 2 else "section"


class _Walker:
    def __init__(self, noun):
        self.noun = noun
        self.articles = []
        self.annexes = []
        self.outline = []
        self.ancestry = {}  # rank -> label
        self.used_ids = set()
        self.cur = None  # AuArticle | AuAnnexPart being filled
        self.cur_group = None
        self.cur_annex = None
        self.cur_struct = None  # outline entry notemargin attaches to
        self.heads = []
        self.counts = {"empty": 0}

    # -- ids -----------------------------------------------------------
    def unique(self, base):
        candidate, n = base, 1
        while candidate in self.used_ids:
            n += 1
            candidate = f"{base}-dup{n}"
        self.used_ids.add(candidate)
        return candidate

    def where(self):
        if self.cur_annex is not None:
            return self.cur_annex.label
        return "the preamble"

    # -- note helpers --------------------------------------------------
    def new_note(self, type_, label, text, after="", rows=None):
        return Note(id="", type=type_, label=label, text=text, after=after, rows=rows)

    def attach_note(self, note):
        g = self.cur_group
        if g is None:
            if self.cur_struct is not None:
                self.cur_struct.setdefault("notes", []).append(note)
                return
            raise NotImplementedError(f"a note ({note.text[:40]!r}) before any heading")
        container = None
        for node in reversed(g.stack):
            if node.level <= 0.5:
                container = node
                break
        (container.notes if container is not None else g.notes).append(note)
        note.after = g.stack[-1].key if g.stack else ""

    # -- closing -------------------------------------------------------
    def settle_flush(self, g, more_points_follow, lead=False, next_level=None):
        if not g.pending_flush:
            return
        text, g.pending_flush = g.pending_flush, ""
        target = None
        if more_points_follow and g.stack:
            # words in the middle of a list belong to the point just above them
            for node in reversed(g.stack):
                if node.level >= 1:
                    target = node
                    break
        if target is None:
            defs = [n for n in g.stack if n.level == 0.5]
            target = defs[0] if defs else (g.stack[0] if g.stack else None)
        if target is None:
            # a provision whose whole body is unnumbered text (a lone subsection2)
            node = Node(0, "", text)
            g.top.append(node)
            g.stack = [node]
            return
        if next_level is not None and next_level > target.level and not target.children and not target.trailing:
            lead = True  # the next item is this one's child: the words are lead-in, so they stay ahead of it
        if lead and not target.children and not target.trailing:
            target.text = (target.text + " " + text).strip()  # "where:" ahead of the definitions
        else:
            target.trailing = (target.trailing + " " + text).strip()

    def flush_buffers(self, g):
        if g.table_buffer:
            text = "\n".join(g.table_buffer)
            g.table_buffer = []
            self.attach_note(self.new_note("table", "Table", text, rows=[[line] for line in text.split("\n")]))
        if g.form_buffer:
            text = "\n".join(g.form_buffer)
            g.form_buffer = []
            self.attach_note(self.new_note("form", "Form", text))

    def end_group(self):
        g = self.cur_group
        if g is None:
            return
        self.settle_flush(g, False)
        self.flush_buffers(g)
        if g.pending_heading:
            self.attach_note(self.new_note("heading", "Heading", g.pending_heading))
            g.pending_heading = ""

    # -- headings ------------------------------------------------------
    def structural(self, para):
        text = norm(para.text)
        m = _HEAD.match(text)
        if not m:
            raise NotImplementedError(f"heading {text!r} (style {para.style}) is not Chapter/Part/Division/Subdivision/Schedule")
        kind, number, title = m.group("type"), m.group("number"), (m.group("title") or "").strip()
        label = f"{kind} {number}"
        if kind in _ANNEX_TYPES:
            self.cur_annex = AuAnnex(
                type=kind.lower(), roman=None, number=number, id=self.unique(f"{kind.lower()}-{slug(number)}"),
                title=title, label=label,
            )
            self.annexes.append(self.cur_annex)
            self.ancestry = {}
            entry = {"kind": "annex", "id": self.cur_annex.id, "label": label, "title": title, "ancestry": []}
            self.outline.append(entry)
            self.cur_struct = entry
            self.cur = None
            self.cur_group = None
            # a schedule's own unnamed part collects subsections that have no ActHead5
            self.new_part(None)
            return
        rank = _RANK[kind]
        prefix = self.cur_annex.id + "-" if self.cur_annex is not None else ""
        ancestry = [self.ancestry[r] for r in sorted(self.ancestry) if r < rank]
        for r in [r for r in self.ancestry if r >= rank]:
            del self.ancestry[r]
        self.ancestry[rank] = label
        entry = {
            "kind": "structure", "id": self.unique(prefix + f"{kind.lower()}-{slug(number)}"),
            "type": kind, "number": number, "label": label, "title": title, "ancestry": ancestry,
        }
        self.outline.append(entry)
        self.cur_struct = entry
        self.cur = None
        self.cur_group = None
        if self.cur_annex is not None:
            self.new_part(None)  # text under a Part/Division/Form heading inside a schedule
            part = self.cur_annex.parts[-1]
            # the heading itself is served on the part it opens, so it is in the tree and not only in `outline`
            part.title = text
            part.label = f"{self.cur_annex.label} {label}"
            self.cur_struct = entry

    def ancestry_list(self):
        return [self.ancestry[r] for r in sorted(self.ancestry)]

    def new_article(self, para):
        text = norm(para.text)
        m = _NUMBER.match(text)
        if not m:
            raise NotImplementedError(f"provision heading {text!r} has no recognisable number")
        number, title = m.group(1), m.group(2).strip()
        self.heads.append((number, title))
        if self.cur_annex is not None:
            self.new_part((number, title))
            return
        label = f"{self.noun} {number}"
        art = AuArticle(
            type=self.noun, number=number, id=self.unique(f"{self.noun}-{slug(number)}"), title=title, label=label,
            repealed=title.strip("() .").lower() == "repealed", ancestry=self.ancestry_list(),
        )
        self.articles.append(art)
        self.outline.append({"kind": "article", "id": art.id, "label": label, "title": title})
        self.cur, self.cur_group, self.cur_struct = art, Group(), None

    def new_part(self, head):
        annex = self.cur_annex
        if head is None:
            part = AuAnnexPart(title=None, label=annex.label)
            part.number = ""
            pid = self.unique(f"{annex.id}-part{len(annex.parts) + 1}")
            part._anon = True
        else:
            number, title = head
            part = AuAnnexPart(title=title, label=f"{annex.label} clause {number}")
            part.number, part.heading = number, f"{number}  {title}"
            part.kind = "operative"
            pid = self.unique(f"{annex.id}-clause-{slug(number)}")
        annex.parts.append(part)
        part.id = pid
        if head is not None:
            self.outline.append({"kind": "annex_part", "id": pid, "label": part.label, "title": head[1], "annex": annex.id})
        self.cur, self.cur_group = part, Group()
        self.cur_struct = None

    # -- paragraphs ----------------------------------------------------
    def place(self, node):
        """Attach `node` under the right parent for its level; return it."""
        g = self.cur_group
        if node.level == 0:
            g.stack = [node]
            g.top.append(node)
            return node
        if not g.stack:
            implicit = Node(0, "", "")
            g.top.append(implicit)
            g.stack = [implicit]
        while len(g.stack) > 1 and g.stack[-1].level >= node.level:
            g.stack.pop()
        if g.stack[-1].level >= node.level and node.level != 0.5:
            g.stack.pop()
        g.stack[-1].children.append(node)
        g.stack.append(node)
        return node

    def paragraph(self, para):
        g = self.cur_group
        if g is None and self.cur_struct is not None and self.cur_annex is None:
            # a Part or Division that carries text of its own and no sections (the Corporations
            # Act's small business guide): kept in order on the heading as typed "text" notes
            txt = norm(para.text)
            if txt:
                self.cur_struct.setdefault("notes", []).append(self.new_note("text", "", txt))
            else:
                self.counts["empty"] += 1
            return
        if g is None:
            raise NotImplementedError(f"text {norm(para.text)[:50]!r} (style {para.style}) outside any provision or schedule")
        style = para.style
        if style in _TABLE_STYLES:
            g.table_buffer.append(norm(para.text))
            return
        if g.table_buffer:
            self.flush_buffers(g)
        if style in _FORM_STYLES:
            g.form_buffer.append(norm(para.text))
            return
        if g.form_buffer:
            self.flush_buffers(g)
        text_norm = norm(para.text)
        if not text_norm:
            self.counts["empty"] += 1
            return
        if style in _LEVEL:
            level = _LEVEL[style]
            if level >= 1 and not _MARK.match(para.text):
                # an unlabelled paragraph/paragraphsub ("if:", "or", closing words) between list items is
                # continuation text of the item above it, never a parent of the items that follow
                if g.pending_flush:
                    g.pending_flush = (g.pending_flush + " " + text_norm).strip()
                else:
                    g.pending_flush = text_norm
                return
            if style == "subsection":
                self.settle_flush(g, False)
            elif level >= 1:
                self.settle_flush(g, True, next_level=level)
            key, text = split_marker(para.text)
            node = Node(level, key or "", text, heading=g.pending_heading if level == 0 else "")
            if level == 0:
                g.pending_heading = ""
            self.place(node)
        elif style == "subsection2":
            if g.pending_flush:  # two runs of closing words in a row stay in order, as one
                g.pending_flush = (g.pending_flush + " " + text_norm).strip()
            else:
                self.settle_flush(g, False)
                g.pending_flush = text_norm
        elif style == "Definition" or (
            style == "SubsectionHead" and any(n.level == 0.5 for n in g.stack) and text_norm.endswith(":")
            and re.search(r"\b(means|includes)\b", text_norm)
        ):
            # (a SubsectionHead printed among definitions, ending "means:" with its paragraphs after it,
            # is a definition whose term line was styled as a heading in the source)
            self.settle_flush(g, False, lead=True)
            g.stack = g.stack[:1]
            if not g.stack:
                implicit = Node(0, "", "")
                g.top.append(implicit)
                g.stack = [implicit]
            term = norm(para.lead_emphasis).rstrip(":;,. ")
            if not term:
                term = re.split(r"\s+(?:means|includes)\b", text_norm)[0].strip()
            node = Node(0.5, term, text_norm, term=term, heading=g.pending_heading)
            g.pending_heading = ""
            s0 = g.stack[0]
            if s0.trailing and not any(c.level == 0.5 for c in s0.children):
                # closing words and "where:" printed ahead of the definitions stay ahead of them
                last = s0.children[-1] if s0.children else s0
                last.trailing = (last.trailing + " " + s0.trailing).strip() if last is not s0 else s0.trailing
                if last is not s0:
                    s0.trailing = ""
            g.stack[0].children.append(node)
            g.stack.append(node)
        elif style == "SubsectionHead":
            self.settle_flush(g, False)
            g.pending_heading = (g.pending_heading + " " + text_norm).strip()
        elif style in _NOTE_STYLES or style == "Penalty":
            self.settle_flush(g, False)
            label = norm(para.text.split("\t", 1)[0]) if "\t" in para.text else ""
            body = norm(para.text.split("\t", 1)[1]) if "\t" in para.text else text_norm
            label = label.rstrip(":").strip()
            if style == "Penalty":
                type_ = "penalty"
            elif (label or body).lower().startswith("example"):
                type_ = "example"
            else:
                type_ = "note"
            note = self.new_note(type_, label, body)
            self.attach_note(note)
        elif style in _NOTE_CONT:
            container = None
            for node in reversed(g.stack):
                if node.level <= 0.5:
                    container = node
                    break
            notes = container.notes if container is not None else g.notes
            if not notes:
                raise NotImplementedError("notepara with no note before it")
            notes[-1].text = (notes[-1].text + " " + text_norm).strip()
        elif style in _TEXT_STYLES:
            self.settle_flush(g, False)
            self.place(Node(0, "", text_norm.lstrip("•").strip(), kind="text", heading=g.pending_heading))
            g.pending_heading = ""
        elif style in _SO_STYLES:
            self.settle_flush(g, False)
            if style in _SO_SUB:
                key, text = split_marker(para.text)
                node = Node(1, key or "", text, kind="simplified_outline")
                self.place(node)
            else:
                body = text_norm.lstrip("•").strip()
                self.place(Node(0, "", body, kind="simplified_outline"))
        else:
            raise NotImplementedError(
                f"paragraph style {style!r} ({text_norm[:50]!r}) near {self.where()}: not handled"
            )

    def table(self, tbl: Table):
        g = self.cur_group
        if g is None:
            if self.cur_struct is None:
                raise NotImplementedError("a table before any heading")
        rows = [["\n".join(norm(p.text) for p in cell if norm(p.text)) for cell in row] for row in tbl.rows]
        text = "\n".join(" | ".join(cell for cell in row) for row in rows)
        if not any(c for r in rows for c in r):
            return
        if g is not None:
            self.settle_flush(g, False)
            if g.table_buffer or g.form_buffer:
                self.flush_buffers(g)
        self.attach_note(self.new_note("table", "Table", text, rows=rows))


def _to_point(node: Node, parent_id: str, parent_label: str, used: set, def_scope: str = "") -> AuPoint:
    if node.term:
        pid = _unique(used, f"{parent_id}-def-{slug(node.term)}")
        label = f'{parent_label}, definition of "{node.term}"'
    else:
        base = f"{parent_id}-{slug(node.key)}" if node.key else f"{parent_id}-p"
        pid = _unique(used, base)
        label = (f"{parent_label}{' ' if parent_label.endswith(chr(34)) else ''}({node.key})"
                 if node.key else parent_label)
    point = AuPoint(
        id=pid, key=node.key, text=node.text, label=label, trailing_text=node.trailing,
        kind=node.kind, notes=[], term=node.term, heading=node.heading,
    )
    point.notes = _notes(node.notes, pid)
    point.sub_points = [_to_point(c, pid, label, used) for c in node.children]
    return point


def _unique(used: set, base: str) -> str:
    candidate, n = base, 1
    while candidate in used:
        n += 1
        candidate = f"{base}-dup{n}"
    used.add(candidate)
    return candidate


def _notes(notes, owner_id):
    for i, note in enumerate(notes, 1):
        note.id = f"{owner_id}-note-{i}"
    return notes


def _to_paragraph(node: Node, art: AuArticle, used: set, n_unnumbered: list) -> AuParagraph:
    if node.key:
        pid = _unique(used, f"{art.id}-{slug(node.key)}")
        label = f"{art.label}({node.key})"
    else:
        n_unnumbered[0] += 1
        pid = _unique(used, f"{art.id}-p{n_unnumbered[0]}")
        label = art.label
    para = AuParagraph(
        id=pid, number=node.key, text=node.text, label=label, trailing_text=node.trailing,
        heading=node.heading, kind=node.kind, ordinal=0,
    )
    para.notes = _notes(node.notes, pid)
    para.points = [_to_point(c, pid, label, used) for c in node.children]
    return para


def _finish_article(art: AuArticle, group: Group, used: set):
    n_unnumbered = [0]
    art.paragraphs = [_to_paragraph(n, art, used, n_unnumbered) for n in group.top]
    for i, p in enumerate(art.paragraphs, 1):
        p.ordinal = i
    art.notes = _notes(art.notes + group.notes, art.id)
    outline_style = any(p.kind == "simplified_outline" for p in art.paragraphs)
    if art.paragraphs and (
        all(p.kind == "simplified_outline" for p in art.paragraphs)
        or (outline_style and re.search(r"simplified outline|^guide to", art.title, re.I))
    ):
        # the lead-in of a "Simplified outline" section is part of the outline, not the law
        art.kind = "simplified_outline"
        for p in art.paragraphs:
            p.kind = "simplified_outline"
            for pt in p.points:
                pt.kind = "simplified_outline"


def _finish_part(part: AuAnnexPart, annex: AuAnnex, group: Group, used: set):
    pid = part.id
    label = part.label
    items = []
    for node in group.top:
        if node.key:
            ident, lab = _unique(used, f"{pid}-{slug(node.key)}"), f"{label}({node.key})"
        else:
            ident, lab = _unique(used, f"{pid}-p{len(items) + 1}"), label
        point = AuPoint(id=ident, key=node.key, text=node.text, label=lab, trailing_text=node.trailing, kind=node.kind,
                        heading=node.heading)
        point.notes = _notes(node.notes, ident)
        point.sub_points = [_to_point(c, ident, lab, used) for c in node.children]
        items.append(point)
    part.items = items
    part.notes = _notes(part.notes + group.notes, pid)
    if items and all(i.kind == "simplified_outline" for i in items):
        part.kind = "simplified_outline"


def _is_toc(style):
    return bool(style) and style.startswith("TOC")


def parse(doc: Docx, collection: str | None) -> Parsed:
    blocks = doc.blocks
    first_head = next(
        (i for i, b in enumerate(blocks) if isinstance(b, Para) and b.style and b.style.startswith("ActHead")), None
    )
    if first_head is None:
        raise NotImplementedError("no ActHead paragraph: not an OPC-styled document")
    end = next(
        (i for i, b in enumerate(blocks) if i > first_head and isinstance(b, Para) and b.style == "ENotesHeading1"),
        len(blocks),
    )
    toc, preliminary = [], []
    stats = {"toc_paragraphs": 0, "header_paragraphs": 0, "empty_paragraphs": 0, "endnote_paragraphs": 0, "divider_paragraphs": 0, "footnotes_not_served": doc.footnote_count}
    for b in blocks[:first_head]:
        paras = [b] if isinstance(b, Para) else [p for row in b.rows for cell in row for p in cell]
        for p in paras:
            top_level = isinstance(b, Para)
            if _is_toc(p.style):
                stats["toc_paragraphs"] += 1
                if p.style == "TOC5":
                    m = _NUMBER.match(norm(re.sub(r"\t\d+$", "", p.text).replace("\t", "  ")))
                    if not m:
                        raise NotImplementedError(f"TOC5 entry {p.text!r} has no number")
                    toc.append((m.group(1), m.group(2).strip()))
            elif p.style == "Header":
                stats["header_paragraphs"] += 1
            elif norm(p.text):
                preliminary.append(norm(p.text))
            elif top_level:
                stats["empty_paragraphs"] += 1

    texts = [norm(p.text) for b in blocks[first_head:end] if isinstance(b, Para) for p in [b]]
    walker = _Walker(unit_noun(collection, texts))
    group_for = {}  # id(unit) -> Group, resolved after the walk

    def finish_current():
        walker.end_group()
        cur, group = walker.cur, walker.cur_group
        if cur is not None and group is not None:
            group_for[id(cur)] = (cur, group, walker.cur_annex)

    for block in blocks[first_head:end]:
        if isinstance(block, Table):
            walker.table(block)
            continue
        style = block.style
        if style == "Header":
            stats["header_paragraphs"] += 1
        elif style is None and norm(block.text) in ("The Schedules", "The Schedule"):
            stats["divider_paragraphs"] += 1  # the label between the sections and the schedules
        elif _is_toc(style):
            stats["toc_paragraphs"] += 1
        elif not norm(block.text) and not (style or "").startswith("ActHead"):
            stats["empty_paragraphs"] += 1
        elif style == "ActHead5":
            finish_current()
            walker.new_article(block)
        elif style and style.startswith("ActHead"):
            finish_current()
            walker.structural(block)
        elif style in _NOTE_STYLES and walker.cur_group is None and walker.cur_struct is not None:
            label = norm(block.text.split("\t", 1)[0]).rstrip(":") if "\t" in block.text else ""
            body = norm(block.text.split("\t", 1)[1]) if "\t" in block.text else norm(block.text)
            walker.cur_struct.setdefault("notes", []).append(walker.new_note("note", label, body))
        else:
            walker.paragraph(block)
    finish_current()
    stats["endnote_paragraphs"] = sum(
        1 for b in blocks[end:] for p in ([b] if isinstance(b, Para) else [q for row in b.rows for c in row for q in c])
    )

    used = set(walker.used_ids)
    for cur, group, annex in group_for.values():
        if isinstance(cur, AuArticle):
            _finish_article(cur, group, used)
        else:
            _finish_part(cur, annex, group, used)
    for entry in walker.outline:
        if "notes" in entry:
            _notes(entry["notes"], entry["id"])
            entry["notes"] = [n.__dict__ for n in entry["notes"]]
    return Parsed(walker.articles, walker.annexes, walker.outline, preliminary, stats, toc, walker.heads)
