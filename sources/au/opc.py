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
from collections import Counter
from dataclasses import dataclass, field

from sources.au.docx import Docx, Para, Table, body_formulas, norm, total_drawings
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
_MARK = re.compile(r"^[ \t“‘\"]*\(([0-9A-Za-z]+)\)[ \t\xa0]*\t")
_RUN_ON = re.compile(r"^[ \t]*(;\s*(?:and|or)|,\s*(?:and|or))\s*\(([0-9A-Za-z]+)\)[ \t\xa0]*\t(.*)$", re.S)
_HEAD = re.compile(
    r"^(?P<type>Chapter|Part|Division|Subdivision|Form|Schedule|Appendix|Attachment|Annex)\s+"
    r"(?P<number>[0-9A-Za-z.\-]+)(?:\s*[—–]\s*(?P<title>.*))?$"
)
_RANK = {"Chapter": 1, "Part": 2, "Division": 3, "Subdivision": 4, "Form": 5}
_ANNEX_TYPES = {"Schedule", "Appendix", "Attachment", "Annex"}
_NUMBER = re.compile(r"^(\d+(?:[A-Z]{1,6}\d+)?[A-Z]{0,6}(?:[-.]\d+[A-Z]{0,6})*)\s+(.*)$")


def _from_part(ancestry: list) -> list:
    """The ancestry from the nearest Part (or Chapter) down: ["Part 7.9"] for a Division of Part 7.9."""
    for i in range(len(ancestry) - 1, -1, -1):
        if ancestry[i].startswith(("Part ", "Chapter ")):
            return ancestry[i:]
    return []


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"


def _bulleted(para, text):
    """The paragraph text with its bullet kept (typed "•" or automatic list numbering)."""
    return text if text.startswith("•") or para.number != "•" else f"• {text}"


_LEVEL_STYLE = {1: "paragraph", 2: "paragraphsub", 3: "paragraphsubsub", 4: "paragraphsubsubsub"}
_ROMAN = re.compile(r"[ivxlcdm]+|[IVXLCDM]+")
_AMBIGUOUS = {"i": "h", "v": "u", "x": "w", "I": "H", "V": "U", "X": "W"}  # a roman numeral or the next letter


def infer_list_style(text: str, stack: list) -> str | None:
    """The paragraph style an UNSTYLED list item should have had, read from its marker and the open items.

    The source sometimes leaves the style off a list paragraph ("\\t(a)\\t..." with no `w:pStyle`, as in s 675(2)
    of the Corporations Act). A digit marker is left alone (it could be a form's footnote); a letter marker is
    paragraph (a), a roman numeral paragraphsub (i), a capital paragraphsubsub (A). An "(i)" is the letter after
    "(h)" when the open list is at "(h)", else a roman numeral.
    """
    m = _MARK.match(text)
    if not m or not stack or not m.group(1).isalpha():
        return None
    key = m.group(1)
    open_items = [n for n in stack if n.level >= 1]
    last_sibling = next((n.key for n in reversed(stack) if n.level == 1), "")
    if key.isupper():
        return _LEVEL_STYLE[3] if open_items else None
    if _ROMAN.fullmatch(key) and not (key in _AMBIGUOUS and last_sibling == _AMBIGUOUS[key]):
        return _LEVEL_STYLE[2] if open_items else _LEVEL_STYLE[1]
    return _LEVEL_STYLE[1]


_VERB = re.compile(r"\b(?:means|includes?|has|have|does|do|also)\b|:\s*see\b", re.I)
_NOT_PART_OF_TERM = {"in", "of", "for", "to", "on", "by", "with", "into", "under", "that", "or", "and", "at", "from",
                     "as", "when", "where", "which", "who", "if"}
_IN_THIS = re.compile(r"^\s*In this [A-Za-z]+( [A-Za-z0-9.]+)?\s*:\s*$")
_DEF_VERB = re.compile(r"\b(?:means|includes|has the meaning)\b|:\s*see\b", re.I)


def definition_term(para, text_norm: str) -> str:
    """The defined term of a definition paragraph.

    Normally the leading italic span. The source sometimes italicises only the first word(s) of the term
    ("*on* a financial market: see ...", "*increase* voting power includes ...", "*Division 3* arrangements has the
    meaning ..."): then up to three plain words between the span and the verb are the rest of the term, unless
    they start a qualifier ("in a company", "of a ...", "or banker", "that a person provides").
    A paragraph that starts in plain text ("A disclosing entity is a *listed disclosing entity* if ...") defines
    the first italic span.
    """
    lead = norm(para.lead_emphasis).strip(":;,. ")
    if not lead:
        spans = [norm(x).strip(":;,. ") for x in para.emphasis_spans if norm(x)]
        if spans:
            return spans[0]
        return re.split(r"\s+(?:means|includes)\b", text_norm)[0].strip()
    if not text_norm.startswith(lead):
        return lead
    rest = text_norm[len(lead):]
    verb = _VERB.search(rest)
    if verb and verb.start() > 0:
        between = rest[:verb.start()]
        words = between.split()
        if (between[:1].isspace() and 1 <= len(words) <= 3 and "," not in between and "(" not in between
                and words[0].lower() not in _NOT_PART_OF_TERM and "." not in between):
            return f"{lead}{between}".rstrip()
    return lead


def unmarked_definition(g, para, text_norm: str) -> bool:
    """An unstyled (or unnumbered `subsection`) paragraph that is a definition: it follows an "In this Act:"
    lead-in, starts with an italic term and says what the term means. The source forgot the `Definition` style."""
    if para.style not in (None, "subsection") or _MARK.match(para.text) or not g.stack:
        return False
    if not _IN_THIS.match(g.stack[0].text) or not norm(para.lead_emphasis):
        return False
    return bool(_DEF_VERB.search(text_norm[len(norm(para.lead_emphasis)):][:160]))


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
    # continuation words this node OWNS: [number of children printed before them, text]
    conts: list = field(default_factory=list)


# A lead-in that introduces another provision's NEW WORDING ("... were replaced by the following section:").
# The printed text after it is quoted: it is not a subsection or paragraph of the provision it is printed in.
_REPLACE_LEAD = re.compile(
    r"\b(?:(?:replaced|substituted)\s+(?:by|with)\s+the\s+following|read\s+as\s+follows)\b[^:]*:\s*$", re.I)
_QUOTE_LEAD = re.compile(r"\b(?:the\s+following|follows)\b[^:]*:\s*$", re.I)
_AMEND_LEAD = re.compile(r"\b(?:replaced|substituted|omitted|inserted|inserting|modified|adding|including|included|read\s+as\s+follows)\b", re.I)
_OPEN_QUOTE = re.compile(r"^[ \t\xa0]*(?:\([0-9A-Za-z]+\)[ \t\xa0]*\t)?[ \t\xa0]*[“‘]")


@dataclass
class Group:
    """Provision-bearing body of an Article or one schedule part."""

    top: list = field(default_factory=list)  # level-0 Nodes
    notes: list = field(default_factory=list)  # attached to the unit itself
    stack: list = field(default_factory=list)
    pending_heading: str = ""
    table_buffer: list = field(default_factory=list)  # standalone Table* paragraphs
    form_buffer: list = field(default_factory=list)
    # quoted wording: `lead` is set by a lead-in paragraph; `quote` while the quoted items are being read
    lead: dict | None = None
    quote: dict | None = None
    penalty: object = None  # the Penalty note whose list ("(a) for an individual - ...") is still being read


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
    def __init__(self, noun, schedule_nouns=None):
        self.noun = noun
        self.schedule_nouns = schedule_nouns or {}
        self.articles = []
        self.annexes = []
        self.outline = []
        self.ancestry = {}  # rank -> label
        self.ancestry_titles = {}  # rank -> title
        self.used_ids = set()
        self.cur = None  # AuArticle | AuAnnexPart being filled
        self.cur_group = None
        self.cur_annex = None
        self.cur_struct = None  # outline entry notemargin attaches to
        self.heads = []
        self.counts = {"empty": 0}
        self.formulas = 0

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
    def continue_text(self, g, level, text):
        """Unlabelled running text (`subsection2`, or a `paragraph`/`paragraphsub` with no marker).

        It belongs to the deepest open item at or above its own indentation level: the item whose lead-in
        introduced the list it follows ("including any circumstances ..." after (c)(i)-(ii) belongs to (c),
        not to (ii)). The owner keeps it with the number of its children printed before it, so closing words
        (after every child), words between two children ("if:") and lead-in words (before the first child)
        stay in the order printed. Later items open under the owner, not under the item above the text.
        """
        owner = None
        for i in range(len(g.stack) - 1, -1, -1):
            if g.stack[i].level <= level:
                owner = i
                break
        if owner is None:
            # a provision whose whole body is unnumbered text (a lone subsection2)
            node = Node(0, "", text)
            g.top.append(node)
            g.stack = [node]
            return
        del g.stack[owner + 1:]
        node = g.stack[owner]
        n = len(node.children)
        if node.conts and node.conts[-1][0] == n:
            node.conts[-1][1] = (node.conts[-1][1] + " " + text).strip()
        else:
            node.conts.append([n, text])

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
            self.ancestry_titles.pop(r, None)
        self.ancestry[rank] = label
        self.ancestry_titles[rank] = title
        # a Division or Subdivision number repeats from Part to Part ("Division 3" 76 times in the Corporations Act):
        # its id and its label are qualified from its Part down, so neither is a counter that shifts when the
        # Register inserts text
        under = _from_part(ancestry) if rank >= _RANK["Division"] else []
        qualified = "-".join(slug(a) for a in under + [label])
        entry = {
            "kind": "structure", "id": self.unique(prefix + (qualified if under else f"{kind.lower()}-{slug(number)}")),
            "type": kind, "number": number, "label": label, "title": title, "ancestry": ancestry,
        }
        if under:
            entry["path"] = ", ".join(under + [label])
        self.outline.append(entry)
        self.cur_struct = entry
        self.cur = None
        self.cur_group = None
        if self.cur_annex is not None:
            self.new_part(None)  # text under a Part/Division/Form heading inside a schedule
            part = self.cur_annex.parts[-1]
            # the heading itself is served on the part it opens, so it is in the tree and not only in `outline`
            part.title = text
            qualified_label = label
            if kind in ("Division", "Subdivision"):
                parents = under or [a for a in ancestry if a.startswith("Division ")]
                qualified_label = ", ".join(parents + [label])
            part.label = f"{self.cur_annex.label} {qualified_label}"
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
        base, kind = f"{self.noun}-{slug(number)}", "operative"
        guide = next((self.ancestry[r] for r in sorted(self.ancestry)
                      if re.fullmatch(r"(?:\w+ ){0,2}guide", self.ancestry_titles.get(r, ""))), None)  # "Small business guide"
        if guide is not None and self.cur_annex is None:
            # a "Small business guide" Part summarises the Act in sections numbered 1..N: they are not the
            # Act's own sections of those numbers, so they cannot share their labels or ids
            label, base, kind = f"{guide} guide, {label}", f"{slug(guide)}-guide-{base}", "guide"
        art = AuArticle(
            type=self.noun, number=number, id=self.unique(base), title=title, label=label, kind=kind,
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
            noun = self.schedule_nouns.get(annex.label, "clause")
            part = AuAnnexPart(title=title, label=f"{annex.label} {noun} {number}")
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

    def attach_formula(self, alt):
        self.formulas += 1
        self.attach_note(self.new_note("formula", "", alt))

    def paragraph(self, para):
        if para.drawings and not norm(para.text):
            self.flush_open(self.cur_group)
        else:
            self._paragraph(para)
        for alt in para.drawings:
            if alt:
                self.attach_formula(alt)

    def _quote_state(self, g, para, style, text_norm):
        """(quoted, base level) for this content item, advancing the quoted-wording state machine.

        A lead-in ("... were replaced by the following section:") opens a region. The quoted region is
        DELIMITED when its first item opens with a quotation mark (it ends after the item that ends with the
        closing mark); otherwise, after a "replaced by the following" lead-in, it is the rest of the provision
        when the lead-in was unnumbered, or runs to the next numbered item at the lead-in's level.
        """
        content = style in _LEVEL or style == "subsection2" or style in _TEXT_STYLES
        if not content:
            return False, 0
        if g.lead is not None and g.quote is None:
            lead, g.lead = g.lead, None
            level = _LEVEL.get(style, 0)
            opens = para.text.count("“") - para.text.count("”") > 0 or re.match(r"^[ \t\xa0]*[“‘]\(?", para.text)
            if lead["amend"] and opens and _OPEN_QUOTE.match(para.text):
                single = bool(re.match(r"^[ \t\xa0]*(?:\([0-9A-Za-z]+\)[ \t\xa0]*\t)?[ \t\xa0]*‘", para.text))
                g.quote = {"mode": "delim", "base": level, "open": 0, "single": single}
            elif lead["replace"] and style != "subsection2":
                g.quote = {"mode": "keyed" if lead["keyed"] else "rest", "base": level, "lead_level": lead["level"]}
        q = g.quote
        if q is None:
            return False, 0
        if q["mode"] == "keyed" and style in _LEVEL and _LEVEL[style] <= q["lead_level"] and _MARK.match(para.text):
            g.quote = None  # the provision's own next numbered item
            return False, 0
        if q["mode"] == "delim":
            if q["single"]:  # ‘...’: the closing mark ends the last quoted item (’ is also the apostrophe)
                q["open"] = 0 if re.search(r"’\.?\s*$", para.text) else 1
            else:
                q["open"] += para.text.count("“") - para.text.count("”")
            if q["open"] <= 0:
                g.quote = None  # the item that closes the quotation is the last quoted one
        return True, q["base"]

    def flush_open(self, g):
        if g is not None:
            self.flush_buffers(g)

    def _paragraph(self, para):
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
        if style is None:
            style = infer_list_style(para.text, g.stack) or style
        if g.penalty is not None:
            if style in _LEVEL and style != "subsection":
                # the amounts printed under "Penalty:" / "Civil penalty:" as a list are part of the penalty,
                # not paragraphs of the offence ("for an individual - 2,000 penalty units; and")
                g.penalty.text = (g.penalty.text + " " + text_norm).strip()
                return
            g.penalty = None
        in_quote, base = self._quote_state(g, para, style, text_norm)
        as_definition = not in_quote and unmarked_definition(g, para, text_norm)
        if style in _LEVEL and not as_definition:
            level = max(_LEVEL[style] - base, 0) if in_quote else _LEVEL[style]
            m = _RUN_ON.match(para.text)
            if m and level >= 1 and g.stack:
                # the source typed the previous item's ending and this item's marker into one paragraph
                # ("; and (e)<tab>take ..."): the ending stays with the item above, the marker opens this one
                above = next((n for n in reversed(g.stack) if n.level == level), g.stack[-1])
                above.text = (above.text + m.group(1)).strip()  # noqa
                para_text = f"\t({m.group(2)})\t{m.group(3)}"
                para = Para(para.index, para.style, para_text, para.number, para.ilvl, para.outline, para.runs, para.in_table, para.drawings, para.underlined)
                text_norm = norm(para_text)
            if _LEVEL[style] >= 1 and not _MARK.match(para.text):
                self.continue_text(g, level, text_norm)
                return
            key, text = split_marker(para.text)
            quoted = in_quote or (
                style == "subsection" and bool(re.match(r"^[ \t\xa0]*[“‘]", para.text)) and bool(_MARK.match(para.text)))
            if quoted and level >= 1:
                quoted = False  # a sub-item of a quoted item: its parent carries the kind
            if quoted:
                # text printed inside the provision that is QUOTED from another provision (an amendment's new
                # wording): not a subsection of this one, so it keeps its marker as plain text, unnumbered
                key, text = "", text_norm
            node = Node(level, key or "", text, heading=g.pending_heading if level == 0 else "",
                        kind="quoted" if quoted else "operative")
            if level == 0:
                g.pending_heading = ""
            self.place(node)
            if not in_quote and _QUOTE_LEAD.search(text_norm):
                g.lead = {"replace": bool(_REPLACE_LEAD.search(text_norm)), "keyed": bool(key), "level": level,
                          "amend": bool(_AMEND_LEAD.search(text_norm))}
        elif style == "subsection2":
            self.continue_text(g, 0.5, text_norm)
        elif style == "Definition" or as_definition or (
            style == "SubsectionHead" and any(n.level == 0.5 for n in g.stack) and text_norm.endswith(":")
            and re.search(r"\b(means|includes)\b", text_norm)
        ):
            # (a SubsectionHead printed among definitions, ending "means:" with its paragraphs after it,
            # is a definition whose term line was styled as a heading in the source)
            g.stack = g.stack[:1]
            if not g.stack:
                implicit = Node(0, "", "")
                g.top.append(implicit)
                g.stack = [implicit]
            term = definition_term(para, text_norm)
            node = Node(0.5, term, text_norm, term=term, heading=g.pending_heading)
            g.pending_heading = ""
            g.stack[0].children.append(node)
            g.stack.append(node)
        elif style == "SubsectionHead":
            g.pending_heading = (g.pending_heading + " " + text_norm).strip()
        elif style in _NOTE_STYLES or style == "Penalty":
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
            if style == "Penalty":
                g.penalty = note
        elif style in _NOTE_CONT:
            container = None
            for node in reversed(g.stack):
                if node.level <= 0.5:
                    container = node
                    break
            notes = container.notes if container is not None else g.notes
            if not notes:
                raise NotImplementedError("notepara with no note before it")
            notes[-1].text = (notes[-1].text + " " + _bulleted(para, text_norm)).strip()
        elif style in _TEXT_STYLES:
            self.place(Node(0, "", _bulleted(para, text_norm), kind="quoted" if in_quote else "text",
                            heading=g.pending_heading))
            g.pending_heading = ""
        elif style in _SO_STYLES:
            if style in _SO_SUB:
                key, text = split_marker(para.text)
                node = Node(1, key or "", text, kind="simplified_outline")
                self.place(node)
            else:
                body = _bulleted(para, text_norm)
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
        if tbl.grid is not None:
            # merged cells: put each cell in the grid column it starts in, so a data cell sits under its header
            aligned = []
            for row, places in zip(rows, tbl.grid):
                out = [""] * tbl.width
                for cell, (start, _span) in zip(row, places):
                    out[start] = cell
                aligned.append(out)
            rows = aligned
        text = "\n".join(" | ".join(cell for cell in row) for row in rows)
        if any(c for r in rows for c in r):
            if g is not None and (g.table_buffer or g.form_buffer):
                self.flush_buffers(g)
            if self.cur_annex is not None and self.cur is not None and not self.cur.heading:
                # A free-standing schedule table is operative content, not a
                # note on the preceding line. Keep each source row citable.
                for row in rows:
                    self.place(Node(0, "", " | ".join(row), kind="table_row"))
            else:
                self.attach_note(self.new_note("table", "Table", text, rows=rows))
        for row in tbl.rows:
            for cell in row:
                for p in cell:
                    for alt in p.drawings:
                        if alt:
                            self.attach_formula(alt)


def _to_point(node: Node, parent_id: str, parent_label: str, used: set, qualifier: str = "",
              separate_marker: bool = False) -> AuPoint:
    if node.term:
        pid = _unique(used, f"{parent_id}-def-{slug(node.term)}")
        label = f'{parent_label}, definition of "{node.term}"'
        if qualifier:
            label += f" {qualifier}"
    else:
        base = f"{parent_id}-{slug(node.key)}" if node.key else f"{parent_id}-p"
        pid = _unique(used, base)
        separator = " " if separate_marker or parent_label.endswith("(quoted)") else ""
        label = f"{parent_label}{separator}({node.key})" if node.key else parent_label
        if qualifier:
            label += f", {qualifier}"
    point = AuPoint(
        id=pid, key=node.key, text=node.text, label=label, trailing_text=node.trailing,
        kind=node.kind, notes=[], term=node.term, heading=node.heading,
    )
    point.notes = _notes(node.notes, pid)
    point.sub_points = _to_points(node.children, pid, label, used, definition_parent=bool(node.term or qualifier))
    _settle(point, node, point.sub_points)
    return point



def _to_points(nodes, parent_id, parent_label, used, definition_parent=False):
    # Repeated bold terms can have distinct printed contexts ("investment in
    # a registered scheme"). Preserve those contexts in the citation and its
    # descendants; fall back to occurrence when the source has no qualifier.
    totals = {}
    for node in nodes:
        if node.term:
            totals[node.term] = totals.get(node.term, 0) + 1
    qualifiers = []
    for node in nodes:
        match = (re.match(rf"^{re.escape(node.term)}\s+(.*?)\s+(?:means|includes)\b", node.text, re.I)
                 if node.term else None)
        qualifiers.append(match.group(1) if match and len(match.group(1)) <= 150 else "")
    repeated_keys = Counter(node.key for node in nodes if node.key and not node.term)
    seen = Counter()
    key_occurrences = Counter()
    out = []
    for node, printed in zip(nodes, qualifiers):
        qualifier = ""
        if node.term and totals[node.term] > 1:
            seen[node.term] += 1
            duplicate = sum(1 for other, q in zip(nodes, qualifiers) if other.term == node.term and q == printed) > 1
            qualifier = printed if printed and not duplicate else f"(occurrence {seen[node.term]})"
        elif node.key and repeated_keys[node.key] > 1:
            key_occurrences[node.key] += 1
            qualifier = f"occurrence {key_occurrences[node.key]}"
        out.append(_to_point(node, parent_id, parent_label, used, qualifier, definition_parent))
    return out

def _settle(unit, node: Node, children: list):
    """Place the continuation words the node owns, by what was printed before them.

    after its last child -> `trailing_text`; before its first -> the end of `text` (lead-in);
    between two children -> `interstitial` [{"after": <id of the child above>, "text": ...}].
    """
    for n_before, text in node.conts:
        if n_before >= len(children):
            unit.trailing_text = (unit.trailing_text + " " + text).strip()
        elif n_before == 0:
            unit.text = (unit.text + " " + text).strip()
        else:
            unit.interstitial.append({"after": children[n_before - 1].id, "text": text})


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


def _quote_citation(node: Node) -> str:
    marker = re.match(r"^[“‘\"]?\(([0-9A-Za-z]+)\)", node.text)
    return "(quoted)" + (f" ({marker.group(1)})" if marker else "")


def _to_paragraph(node: Node, art: AuArticle, used: set, n_unnumbered: list, suffix: str) -> AuParagraph:
    if node.key:
        pid = _unique(used, f"{art.id}-{slug(node.key)}")
        label = f"{art.label}({node.key})"
    else:
        n_unnumbered[0] += 1
        pid = _unique(used, f"{art.id}-p{n_unnumbered[0]}")
        label = art.label
        if art.kind in ("simplified_outline", "guide"):
            label = f"{art.label}, paragraph {n_unnumbered[0]}"
        if suffix:
            label = f"{art.label}{suffix}"
    para = AuParagraph(
        id=pid, number=node.key, text=node.text, label=label, trailing_text=node.trailing,
        heading=node.heading, kind=node.kind, ordinal=0,
    )
    para.notes = _notes(node.notes, pid)
    para.points = _to_points(node.children, pid, label, used)
    _settle(para, node, para.points)
    if node.kind == "quoted":
        _set_kind(para, "quoted")
    return para


def _set_kind(unit, kind):
    unit.kind = kind
    for child in getattr(unit, "points", None) or getattr(unit, "sub_points", None) or []:
        _set_kind(child, kind)


def _is_outline(art: AuArticle, group: Group) -> bool:
    kinds = [n.kind for n in group.top]
    return bool(kinds) and (
        all(k == "simplified_outline" for k in kinds)
        or (any(k == "simplified_outline" for k in kinds) and re.search(r"simplified outline|^guide to", art.title, re.I))
    )


def _finish_article(art: AuArticle, group: Group, used: set):
    if art.kind == "operative" and _is_outline(art, group):
        # the lead-in of a "Simplified outline" section is part of the outline, not the law: it is labelled as
        # what it is so a citation of it cannot read as the operative section of the same number
        art.kind = "simplified_outline"
        art.label = f"{art.label} (simplified outline)"
    n_unnumbered = [0]
    quote_counts = Counter(_quote_citation(n) for n in group.top if n.kind == "quoted" and not n.key)
    quote_occurrences = Counter()
    art.paragraphs = []
    for node in group.top:
        suffix = ""
        if node.kind == "quoted" and not node.key:
            citation = _quote_citation(node)
            suffix = f" {citation}"
            if quote_counts[citation] > 1:
                quote_occurrences[citation] += 1
                suffix += f", occurrence {quote_occurrences[citation]}"
        elif not node.key and n_unnumbered[0] and art.kind not in ("simplified_outline", "guide"):
            ordinal = n_unnumbered[0] + 1
            suffix = f", note (paragraph {ordinal})" if node.text.startswith("Note:") else f", paragraph {ordinal}"
        art.paragraphs.append(_to_paragraph(node, art, used, n_unnumbered, suffix))
    for i, p in enumerate(art.paragraphs, 1):
        p.ordinal = i
    art.notes = _notes(art.notes + group.notes, art.id)
    if art.kind != "operative":
        for p in art.paragraphs:
            _set_kind(p, art.kind)


# An item of an amending schedule part: "3.12 After subsection 1021C(5)" in "Part 3" (the item number starts
# with the part's own number). Its instruction ("insert") and the text it inserts follow as separate units.
_AMENDING_ITEM = re.compile(r"^(\d+[A-Z]{0,3}\.\d+[A-Z]{0,3})\s+\S")
_PART_NUMBER = re.compile(r"\bPart (\d+[A-Z]{0,3})$")
_INSTRUCTION = re.compile(r"^(?:insert|omit|substitute|repeal|after|before|add|omit and substitute)\b[^.]{0,60}$", re.I)
_INSERTED_SECTION = re.compile(r"^(\d+[A-Z]{0,3})\s+[A-Z]")


def _amending_labels(part: AuAnnexPart, annex: AuAnnex, top: list) -> list:
    """The label base for each top-level unit of a part that holds amending items, or None per unit when the part
    holds none. A unit belongs to the item whose number line ("3.12 After subsection 1021C(5)") precedes it:
    "Schedule 10BA, Part 3, item 3.12" is the line itself, "... item 3.12, instruction" the "insert",
    "... item 3.12, text" the words an instruction names, "... item 3.12, inserted text" (or "inserted section
    1017I" when a section number heads it) what is inserted. A word repeated within one item is numbered."""
    found = _PART_NUMBER.search(part.label)
    if not found or part.label[: -len(found.group(0))].strip() != annex.label:
        return [None] * len(top)
    prefix = f"{annex.label}, {found.group(0)}"
    out, item, section, seen = [], None, "", {}
    for node in top:
        if node.kind == "text" and not node.key:
            head = _AMENDING_ITEM.match(node.text)
            if head and head.group(1).startswith(found.group(1) + "."):
                item, section, seen = f"{prefix}, item {head.group(1)}", "", {}
                out.append(item)
                continue
        if item is None:
            out.append(None)
            continue
        if node.kind == "text" and not node.key:
            if _INSTRUCTION.match(node.text.strip()):
                role = "instruction"
            else:
                role = "text"
                numbered = _INSERTED_SECTION.match(node.text)
                if numbered:
                    section = numbered.group(1)
        else:
            role = f"inserted section {section}" if section else "inserted text"
        seen[role] = seen.get(role, 0) + 1
        out.append((item, role, seen[role]))
    # a role used more than once in an item is numbered ("instruction 1", "instruction 2")
    counts = {}
    for entry in out:
        if isinstance(entry, tuple):
            counts[(entry[0], entry[1])] = max(counts.get((entry[0], entry[1]), 0), entry[2])
    return [f"{e[0]}, {e[1]}" + (f" {e[2]}" if counts[(e[0], e[1])] > 1 and not e[1].startswith("inserted") else "")
            if isinstance(e, tuple) else e for e in out]


def _finish_part(part: AuAnnexPart, annex: AuAnnex, group: Group, used: set):
    pid = part.id
    label = part.label
    items = []
    amending = _amending_labels(part, annex, group.top)
    taken = set()
    table_row = 0
    keys = Counter(node.key for node, base in zip(group.top, amending) if base is None and node.kind != "table_row")
    occurrences = Counter()
    for node, base in zip(group.top, amending):
        if node.kind == "table_row":
            table_row += 1
            ident = _unique(used, f"{pid}-row-{table_row}")
            lab = f"{label}, table row {table_row}"
        elif base is not None:
            lab = f"{base}({node.key})" if node.key else base
            if lab in taken:  # two units of one item with nothing to tell them apart: numbered by occurrence
                n = 2
                while f"{lab}, occurrence {n}" in taken:
                    n += 1
                lab = f"{lab}, occurrence {n}"
            taken.add(lab)
            ident = _unique(used, f"{pid}-{slug(node.key)}" if node.key else f"{pid}-p{len(items) + 1}")
        elif node.key:
            ident, lab = _unique(used, f"{pid}-{slug(node.key)}"), f"{label}({node.key})"
            if keys[node.key] > 1:
                occurrences[node.key] += 1
                lab += f", occurrence {occurrences[node.key]}"
        else:
            ident, lab = _unique(used, f"{pid}-p{len(items) + 1}"), label
            if keys[""] > 1 or node.kind == "simplified_outline":
                lab = f"{label}, paragraph {len(items) + 1}"
        point = AuPoint(id=ident, key=node.key, text=node.text, label=lab, trailing_text=node.trailing, kind=node.kind,
                        heading=node.heading)
        point.notes = _notes(node.notes, ident)
        point.sub_points = _to_points(node.children, ident, lab, used)
        _settle(point, node, point.sub_points)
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
            elif top_level and not p.drawings:
                stats["empty_paragraphs"] += 1

    texts = [norm(p.text) for b in blocks[first_head:end] if isinstance(b, Para) for p in [b]]
    # Schedule provisions can use a different noun from the host Act. Infer it
    # only from that schedule's own text; otherwise retain the historical clause.
    schedule_texts = {}
    current_schedule = None
    for block in blocks[first_head:end]:
        if not isinstance(block, Para):
            continue
        if block.style and block.style.startswith("ActHead"):
            head = _HEAD.match(norm(block.text))
            if head and head.group("type") in _ANNEX_TYPES:
                current_schedule = f"{head.group('type')} {head.group('number')}"
                schedule_texts.setdefault(current_schedule, [])
        if current_schedule:
            schedule_texts[current_schedule].append(norm(block.text))
    schedule_nouns = {}
    for label, parts in schedule_texts.items():
        blob = " ".join(parts)
        counts = {noun: len(re.findall(rf"\bthis {noun}\b", blob, re.I))
                  for noun in ("section", "clause")}
        if max(counts.values()) >= 2 and counts["section"] > counts["clause"]:
            schedule_nouns[label] = "section"
    walker = _Walker(unit_noun(collection, texts), schedule_nouns)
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
        elif not norm(block.text) and not block.drawings and not (style or "").startswith("ActHead"):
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
    served = body_formulas(blocks[first_head:end])
    if walker.formulas != len(served):
        raise NotImplementedError(f"{len(served)} formulas in the body but {walker.formulas} served")
    stats["formulas_served"] = walker.formulas
    stats["graphics_omitted"] = total_drawings(doc) - walker.formulas
    stats["endnote_paragraphs"] = sum(
        1 for b in blocks[end:] for p in ([b] if isinstance(b, Para) else [q for row in b.rows for c in row for q in c])
    )

    repeated = Counter(article.label for article in walker.articles)
    qualified = Counter()
    for article in walker.articles:
        if repeated[article.label] > 1:
            owner = _from_part(article.ancestry)
            if owner:
                article.label = ", ".join([*owner, article.label])
            qualified[article.label] += 1
            if qualified[article.label] > 1:
                article.label += f", occurrence {qualified[article.label]}"

    used = set(walker.used_ids)
    for cur, group, annex in group_for.values():
        if isinstance(cur, AuArticle):
            _finish_article(cur, group, used)
        else:
            _finish_part(cur, annex, group, used)
    labels = {a.id: a.label for a in walker.articles}
    for entry in walker.outline:
        if entry["kind"] == "article":
            entry["label"] = labels[entry["id"]]
        if "notes" in entry:
            _notes(entry["notes"], entry["id"])
            entry["notes"] = [n.__dict__ for n in entry["notes"]]
    return Parsed(walker.articles, walker.annexes, walker.outline, preliminary, stats, toc, walker.heads)
