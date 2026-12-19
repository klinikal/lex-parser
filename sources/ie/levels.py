"""Turn the flat paragraphs of one Irish provision into a Paragraph/Point tree.

Neither source marks subsections, paragraphs or subparagraphs as elements: an
Act's XML has a flat run of <p>, an S.I.'s HTML a flat run of table rows, and
the structure is in the text ("(1)", "(a)", "(i)"). This module recovers it.

Levels, outermost first:  (1)  (a)  (i)  (I)  (A)
  number  alpha  roman  Roman  Alpha

A marker is read as the next sibling at a level that is open (strict
successor: (b) after (a), (iii) after (ii), (1A) after (1), (aa) after (a)),
else as the first child of a new level ((a), (i), (A), (I), (1)), else as a
sibling after a gap (a repealed provision leaves no placeholder). "(i)" after
"(h)" is a sibling letter unless "(h)" ends in a colon or dash, which makes it
the first roman child. Nothing is guessed silently: a marker none of those rules
accept is recorded in `warnings` and the invariants fail the document.

Text that is not a marker becomes an unnumbered Point (key ""), so definitions
("term" means ...) are separate citable units. Text inside an amending quotation
("... is amended by inserting the following: "5A. (1) ...") is never split: it
belongs to the instrument being amended, so it is kept whole, in place, as one
quoted Point (id suffix "-q<n>") and never as a numbered provision of this one.
"""

import re
from dataclasses import dataclass, field

from common.schema import Amendment, Paragraph, Point
from sources.ie.text import CLOSE_QUOTE, OPEN_QUOTE, quote_depth

# a roman numeral may run past four letters: (xviii), (xxxviii)
MARKER_RE = re.compile(r"^\(\s*([0-9]+[A-Z]{0,3}|[a-z]{1,4}|[A-Z]{1,4}|[ivxlcdm]{5,8}|[IVXLCDM]{5,8})\s*\)\s*")

# "I." / "II." printed without brackets (some S.I.s number a sub-list this way).
DOT_MARKER_RE = re.compile(r"^([IVXLCDM]{1,6})\.\s+(?=\S)")

# What an item that introduces quoted amending text looks like.
_INTRO_RE = re.compile(r"\b(insert\w*|substitut\w*|adding|added|replac\w*)\b", re.IGNORECASE)
_INTRO_END = (":", "\u2014", "\u2013", "-")
# An introduction whose quotation carries no quote marks, only a deeper indent
# (the LRC and eISB print an amending Act's inserted subsections this way).
# The amending verb comes BEFORE "the following" ("substituted by the following:"). "contain the
# following texts, inserting the appropriate information ..." is an ordinary list, not an amendment.
_FOLLOWING_RE = re.compile(
    r"\b(?:insert\w*|substitut\w*|adding|added|replac\w*)\b[^:]{0,200}?\bthe following\b", re.IGNORECASE
)

# A line that is only the connective between two list items ("...;" / "and" / "(b) ...").
CONNECTOR_RE = re.compile(r"^[,;]?\s*(?:and|or)\s*[,;.]?$", re.IGNORECASE)

# What a repealed provision's empty shell reads as: the LRC's own printed placeholder.
OMITTED = "[\u2026]"

_DEF_RE = re.compile(
    "^\u201c[^\u201d]+\u201d(?:\\s*(?:,|and|or)\\s*\u201c[^\u201d]+\u201d)*\\s+"
    r"(?:means|includes?|has|have|shall|is|are|does|in relation)\b"
)

# A line opening with a quote mark starts a defined term, not a continuation (the LRC prints some
# of its own additions with straight quotes).
_QUOTE_STARTS = ("\u201c", "\"", "\u2018")

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}

DEPTH = {"num": 1, "alpha": 2, "roman": 3, "Roman": 4, "Alpha": 5}


@dataclass
class Item:
    """One source paragraph, already rendered to text."""

    text: str
    amendments: list = field(default_factory=list)  # Amendment objects touching this paragraph
    plain: bool = False  # never read a marker (a table row)
    indent: float | None = None  # printed left indent, where the source gives one


def _roman_value(letters: str):
    """Value of a valid roman numeral (any case), else None."""
    low = letters.lower()
    if not low or any(ch not in _ROMAN for ch in low):
        return None
    total = 0
    for i, ch in enumerate(low):
        value = _ROMAN[ch]
        total += -value if i + 1 < len(low) and _ROMAN[low[i + 1]] > value else value
    # Reject non-canonical forms ("iiii", "vv"): they are not numerals.
    canon = ""
    n = total
    for sym, val in (("m", 1000), ("cm", 900), ("d", 500), ("cd", 400), ("c", 100), ("xc", 90),
                     ("l", 50), ("xl", 40), ("x", 10), ("ix", 9), ("v", 5), ("iv", 4), ("i", 1)):
        while n >= val:
            canon += sym
            n -= val
    return total if canon == low else None


def _roman_split(key: str):
    """(value, suffix) for a roman key with an optional inserted-letter suffix ("iia")."""
    for cut in range(len(key), 0, -1):
        value = _roman_value(key[:cut])
        suffix = key[cut:]
        if value is not None and len(suffix) <= 2 and suffix.islower() | (suffix == ""):
            return value, suffix
    return None


def kinds_of(key: str) -> list[str]:
    """Which levels a marker key could belong to."""
    if re.fullmatch(r"[0-9]+[A-Z]{0,3}", key):
        return ["num"]
    kinds = []
    if key.islower():
        kinds.append("alpha")
        if _roman_split(key) is not None:
            kinds.append("roman")
    elif key.isupper():
        kinds.append("Alpha")
        if _roman_split(key.lower()) is not None:
            kinds.append("Roman")
    return kinds


def _order(kind: str, key: str):
    """A sortable position of `key` within its level."""
    if kind == "num":
        m = re.fullmatch(r"([0-9]+)([A-Z]*)", key)
        return (int(m.group(1)), m.group(2))
    if kind in ("alpha", "Alpha"):
        return (ord(key[0].lower()), key[1:].lower())
    split = _roman_split(key.lower())
    return (split[0], split[1])


_FIRST = {"num": "1", "alpha": "a", "roman": "i", "Alpha": "A", "Roman": "I"}


def _is_first(kind: str, key: str) -> bool:
    return key == _FIRST[kind]


def _follows(kind: str, prev_key: str, key: str) -> bool:
    """Strict successor of `prev_key` at the same level."""
    a, b = _order(kind, prev_key), _order(kind, key)
    if kind in ("alpha", "Alpha"):
        if len(key) == 1 and b[0] == a[0] + 1:
            return True
        if prev_key.lower() == "z" and key.lower() == "aa":  # (z) is followed by (aa), (ab) ...
            return True
        return b[0] == a[0] and b[1] > a[1]
    return (b[0] == a[0] + 1 and b[1] == "") or (b[0] == a[0] and b[1] > a[1])


def _gap_follows(kind: str, prev_key: str, key: str) -> bool:
    return _order(kind, key) > _order(kind, prev_key)

# --------------------------------------------------------------------------- amending quotations

_VERBS = (("insert", "inserted"), ("substitut", "substituted"), ("replac", "substituted"), ("add", "added"))
_NOUN_RE = re.compile(r"\b(section|regulation|article|paragraph|part|chapter|schedule|rule)s?\b", re.IGNORECASE)
_QUOTE_LEAD_RE = re.compile("^[\\s\u201c\u2018\"']+")
# "25H. (1)", "52A.(1)", "33ANA.\u2014 (1)", "19. In this Chapter": a section number opening the line, or
# a short title and then the number ("Application of Part to credit unions. 33ANA.\u2014 (1)")
_DOT_LEAD_RE = re.compile(r"^(\d+[A-Z]{0,3})\s*\.\s*(?:[\u2014\u2013-]\s*)?(?=\(|[A-Z\u2018\u201c])")
_DOT_TITLED_RE = re.compile(r"^[^()]{3,160}?\.\s+(\d+[A-Z]{1,3})\s*\.\s*(?:[\u2014\u2013-]\s*)?(?=\()")


def _quote_verb(lead: str) -> str:
    low = lead.lower()
    found = [(low.find(word), name) for word, name in _VERBS if word in low]
    return min(found)[1] if found else "quoted"


def _lead_marker(line: str):
    """("dot", "25H") for a section number opening the line, (kinds, "(bf)" key) for a bracketed
    marker, else None. The opening quote mark is ignored."""
    text = _QUOTE_LEAD_RE.sub("", line)
    m = _DOT_LEAD_RE.match(text) or _DOT_TITLED_RE.match(text)
    if m:
        return ("dot", m.group(1))
    m = MARKER_RE.match(text)
    return (tuple(kinds_of(m.group(1))), m.group(1)) if m and kinds_of(m.group(1)) else None


def split_quote(lines: list[str], lead: str = ""):
    """[(start, end, marker label)]: the top-level units of an amending quotation, as line ranges.

    The top level is the kind of the quotation's first marker ("25H." for inserted sections, "(bf)"
    for inserted paragraphs); a line starts a new unit when it carries that kind of marker and is
    the next one in turn (or, for section numbers, a later one). Lines before the first marker are a
    unit of their own, except a title directly above a section number, which belongs to the section.
    Everything is kept, in order: only the boundaries are decided here."""
    marks = [_lead_marker(line) for line in lines]
    first = next((i for i, m in enumerate(marks) if m), None)
    if first is None:
        return [(0, len(lines), "text")]
    dot = marks[first][0] == "dot"
    top = {"dot"} if dot else set(marks[first][0])
    starts, prev = [], None
    for i, m in enumerate(marks):
        if not m:
            continue
        if dot:
            if m[0] == "dot" and (prev is None or _order("num", m[1]) > _order("num", prev)):
                starts.append(i)
                prev = m[1]
        elif m[0] != "dot":
            kinds = top & set(m[0])
            if kinds and (prev is None or any(_follows(k, prev, m[1]) for k in kinds)):
                starts.append(i)
                prev = m[1]
    marker_at = list(starts)
    for n in range(1, len(starts)):
        # a title line (short, no closing punctuation) directly above a section number is its heading
        at = starts[n]
        while (
            dot and at - 1 > starts[n - 1] and marks[at - 1] is None and len(lines[at - 1]) <= 160
            and not lines[at - 1].rstrip().endswith((".", ";", ":", ",", "\u2014", "\u2013", "-", "\u201d"))
        ):
            at -= 1
        starts[n] = at
    units = []
    if starts[0] > 0:
        if dot:
            starts[0] = 0
        else:
            head = re.match(r"^[\s\u201c\u2018\"']*((?:Schedule|Part|Chapter)\s+[0-9A-Z]+)\b", lines[0])
            units.append((0, starts[0], head.group(1) if head else "text"))
    noun = (_NOUN_RE.search(lead).group(1).lower() if _NOUN_RE.search(lead) else "section") if dot else ""
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        key = marks[marker_at[n]][1]
        units.append((start, end, f"{noun} {key}" if dot else f"({key})"))
    return units



@dataclass
class _Entry:
    kind: str  # "num" "alpha" "roman" "Alpha" "Roman" or "plain" or "base"
    depth: float
    key: str
    node: object  # Paragraph or Point
    node_id: str
    label: str
    sep: str = ""  # what joins a child's "(key)" to this label: ", " under a definition


def classify_quotes(items: list[Item]) -> list[bool]:
    """Per item: is it part of an amending quotation (never split into provisions)?

    A quotation starts at an item that begins with an opening quote and either leaves
    a quote open at its end, or follows an item that introduces inserted or substituted
    text (ends in a colon or dash and says "insert"/"substitut..."). It continues while
    a quote is open. Where the source prints the inserted text without quote marks
    (deeper indent only), an introduction that says "the following ...:" opens a block
    that lasts while the indent stays deeper than the introduction's.
    """
    flags = []
    depth = 0
    prev_struct = ""
    prev_indent = None
    block_indent = None  # indent-delimited block in progress
    for item in items:
        text = item.text
        if depth > 0:
            flags.append(True)
            depth = max(depth + quote_depth(text), 0)
            continue
        if block_indent is not None:
            if text and item.indent is not None and item.indent > block_indent:
                flags.append(True)
                depth = max(quote_depth(text), 0)
                continue
            block_indent = None
        starts = text.startswith(OPEN_QUOTE)
        after = quote_depth(text)
        intro = prev_struct.rstrip().endswith(_INTRO_END) and bool(_INTRO_RE.search(prev_struct))
        # "(a) by inserting the following after the definition of "deposit broker";" (a semicolon
        # where the instrument means a colon, S.I. 375/2017 regulation 142)
        intro = intro or (prev_struct.rstrip().endswith(";") and bool(_FOLLOWING_RE.search(prev_struct)))
        if starts and (after > 0 or intro) and not (not intro and _DEF_RE.match(text)):
            flags.append(True)
            depth = max(after, 0)
            continue
        if (
            text and intro and _FOLLOWING_RE.search(prev_struct)
            and item.indent is not None and prev_indent is not None and item.indent > prev_indent
        ):
            flags.append(True)
            block_indent = prev_indent
            depth = max(after, 0)
            continue
        flags.append(False)
        if text:
            prev_struct, prev_indent = text, item.indent
    return flags


def definition_label(text: str) -> str | None:
    """`definition of “bank”` for a unit that opens with a defined term (the same test as the glossary,
    `definitions.extract_definitions`), else None: the Canadian `section 2, definition of “bank”`
    form, a definition being cited by its term and never by a number."""
    from sources.ie.definitions import _LEAD_RE, _MEANS_RE, _TERM_RE

    lead = _LEAD_RE.match(text)
    if not lead:
        return None
    terms = [t.strip() for t in _TERM_RE.findall(lead.group(0))]
    quoted = " and ".join(f"\u201c{term}\u201d" for term in terms)
    rest = text[lead.end():].strip()
    if len(terms) == 1 and rest in {";", "."}:
        return f"expression {quoted}"
    if not terms or not (_MEANS_RE.match(rest) or rest in {"\u2014", "\u2013", ":"}):
        return None
    label = f"definition of {quoted}"
    scope = re.match(r"in relation to ([^,]+),", rest, re.IGNORECASE)
    return f"{label} (in relation to {scope[1]})" if scope else label


class Builder:
    def __init__(self, article_id: str, article_label: str):
        self.article_id = article_id
        self.article_label = article_label
        self.paragraphs: list[Paragraph] = []
        self.article_amendments: list[Amendment] = []
        self.warnings: list[str] = []
        self.gaps: list[str] = []
        self._stack: list[_Entry] = []
        self._used: set[str] = set()
        self._counter: dict[str, int] = {}
        self._unnumbered = 0
        self._tail = None  # (node, field) where the last words of the source were put

    # --- ids -------------------------------------------------------------
    def _unique(self, base: str) -> str:
        candidate, n = base, 1
        while candidate in self._used:
            n += 1
            candidate = f"{base}-dup{n}"
        self._used.add(candidate)
        return candidate

    def _next(self, parent_id: str, tag: str) -> str:
        key = f"{parent_id}|{tag}"
        self._counter[key] = self._counter.get(key, 0) + 1
        return f"{parent_id}-{tag}{self._counter[key]}"

    # --- node creation ---------------------------------------------------
    def _new_paragraph(self, key: str, text: str, amendments) -> _Entry:
        if key:
            node_id = self._unique(f"{self.article_id}-{key}")
        else:
            self._unnumbered += 1  # never the article's own id: every id in a document is unique
            node_id = self._unique(f"{self.article_id}-p{self._unnumbered}")
        label = f"{self.article_label}({key})" if key else self.article_label
        para = Paragraph(
            id=node_id, number=key, text=text, label=label,
            amendments=list(amendments), ordinal=len(self.paragraphs) + 1,
        )
        self.paragraphs.append(para)
        self._tail = (para, "text")
        return _Entry("num" if key else "base", 1, key, para, node_id, label)

    def _children(self, node):
        return node.points if isinstance(node, Paragraph) else node.sub_points

    def _new_point(self, parent: _Entry, key: str, text: str, amendments, tag: str | None = None,
                   label: str | None = None) -> _Entry:
        sep = ""
        if key:
            node_id = self._unique(f"{parent.node_id}-{key}")
            label = f"{parent.label}{parent.sep}({key})"
        else:
            node_id = self._unique(self._next(parent.node_id, tag or "u"))
            term = definition_label(text) if label is None and tag is None else None
            if term:
                label, sep = f"{parent.label}, {term}", ", "
            elif label is None:
                ordinal = self._counter[f"{parent.node_id}|u"]
                label, sep = f"{parent.label}, text block {ordinal}", ", "
        point = Point(id=node_id, key=key, text=text, label=label, amendments=list(amendments))
        self._children(parent.node).append(point)
        self._tail = (point, "text")
        return _Entry("", 0, key, point, node_id, label, sep)

    @staticmethod
    def _attach_amendments_to(node, amendments):
        node.amendments.extend(amendments)

    def _attach_amendments(self, amendments):
        if not amendments:
            return
        target = self._stack[-1].node if self._stack else None
        if target is None:
            self.article_amendments.extend(amendments)
        else:
            target.amendments.extend(amendments)

    # --- marker resolution -----------------------------------------------
    def _resolve(self, key: str, strict: bool = False):
        """(kind, keep, parent_index): keep stack[:keep], parent is stack[parent_index]."""
        kinds = kinds_of(key)
        if not kinds:
            return None
        # 1. strict sibling at an open level, deepest first.
        for index in range(len(self._stack) - 1, -1, -1):
            entry = self._stack[index]
            for kind in kinds:
                if entry.kind == kind and _follows(kind, entry.key, key):
                    # "(i)" after "(h)": a sibling letter, unless "(h)" opens a list.
                    if kind in ("alpha", "Alpha"):
                        roman = "roman" if kind == "alpha" else "Roman"
                        lead = getattr(entry.node, "text", "").rstrip()
                        opened = bool(getattr(entry.node, "sub_points", None))
                        if roman in kinds and _is_first(roman, key) and not opened and lead.endswith((":", "\u2014", "\u2013", "-")):
                            return (roman, index + 1, index)
                    return (kind, index, index - 1)
        # 2. first child of a new level.
        for kind in kinds:
            if _is_first(kind, key):
                if kind == "num":
                    return (kind, 0, -1)
                keep = len(self._stack)
                while keep > 0 and self._stack[keep - 1].depth >= DEPTH[kind]:
                    keep -= 1
                if keep > 0:
                    return (kind, keep, keep - 1)
        if strict:
            return None
        # 3. sibling after a gap (a repealed provision leaves no placeholder).
        if "num" in kinds and (not self._stack or self._stack[0].kind == "base"):
            self.gaps.append(f"{self.article_label}: ({key}) with no ({'1'}) before it")
            return ("num", 0, -1)
        for index in range(len(self._stack) - 1, -1, -1):
            entry = self._stack[index]
            for kind in kinds:
                if entry.kind == kind and _gap_follows(kind, entry.key, key):
                    self.gaps.append(f"{self.article_label}: ({key}) after ({entry.key})")
                    return (kind, index, index - 1)
        return None

    # --- main loop -------------------------------------------------------
    def feed(self, items: list[Item]):
        quoted = classify_quotes(items)
        run: list[tuple[str, list]] = []  # the amending quotation in progress: (line, amendments)
        for item, is_quote in zip(items, quoted):
            text = item.text
            if not text:
                self._attach_amendments(item.amendments)
                continue
            if is_quote:
                run.append((text, item.amendments))
                continue
            if run:
                self._emit_quote(run)
                run = []
            marker = None if item.plain else MARKER_RE.match(text)
            if marker is None and not item.plain and self._stack:
                dotted = DOT_MARKER_RE.match(text)
                if dotted and self._try_dotted(item, dotted):
                    continue
            if marker is None:
                if not item.plain and self._tail is not None and CONNECTOR_RE.match(text):
                    self._append_tail(text)  # "...;" "and" "(b) ...": the word belongs to the item it follows
                else:
                    self._feed_plain(item)
            else:
                self._feed_marker(item, marker)
        if run:
            self._emit_quote(run)

    def _emit_quote(self, run):
        """An amending quotation: text of ANOTHER instrument, never this one's provisions. It is
        split at its own top-level markers ("25H.", "25I." or "(bf)", "(bg)") into one quoted unit
        each, labelled through the amending provision ("Regulation 142(4), inserted section 25H")."""
        if not self._stack:
            self._stack.append(self._new_paragraph("", "", []))
        parent = self._stack[-1]
        lead = getattr(parent.node, "text", "")
        verb = _quote_verb(lead)
        for start, end, marker in split_quote([line for line, _ in run], lead):
            text = " ".join(line for line, _ in run[start:end])
            label = f"{parent.label}, {verb} {marker}"
            point = self._new_point(parent, "", text, [], tag="q", label=label).node
            for _, amendments in run[start:end]:
                point.amendments.extend(amendments)

    def _append_tail(self, text: str):
        node, field_name = self._tail
        setattr(node, field_name, f"{getattr(node, field_name)} {text}".strip())

    def _close_with(self, node, text: str):
        """Closing words after a list ("... shall so notify the Bank") are the trailing_text of
        the node whose list they close, never a point of their own."""
        node.trailing_text = f"{node.trailing_text} {text}".strip()
        self._tail = (node, "trailing_text")

    def _append_to(self, node, text: str, amendments):
        node.text = f"{node.text} {text}".strip()
        node.amendments.extend(amendments)
        self._tail = (node, "text")

    def _try_dotted(self, item: Item, dotted) -> bool:
        key = dotted.group(1)
        if "Roman" not in kinds_of(key):
            return False
        resolved = self._resolve(key, strict=True)
        if resolved is None or resolved[0] != "Roman":
            return False
        kind, keep, parent_index = resolved
        del self._stack[keep:]
        parent = self._stack[parent_index]
        new = self._new_point(parent, key, item.text[dotted.end():], item.amendments)
        new.kind, new.depth = kind, DEPTH[kind]
        self._stack.append(new)
        return True

    def _feed_plain(self, item: Item):
        text = item.text
        if not self._stack:
            entry = self._new_paragraph("", text, item.amendments)
            self._stack.append(entry)
            return
        # Drop a previous unnumbered text block: it does not parent what follows.
        while self._stack and self._stack[-1].kind == "":
            self._stack.pop()
        base = self._stack[0]
        deeper = len(self._stack) > 1
        top = self._stack[-1]
        if deeper and not getattr(top.node, "sub_points", None) and getattr(top.node, "text", "").rstrip().endswith(
            (":", "\u2014", "\u2013", "-")
        ):
            # "(d) the following statement:" and the words that follow it belong to (d).
            self._new_point(top, "", text, item.amendments)
            return
        closing = deeper and text[:1].islower()
        if closing:
            parent_index = len(self._stack) - 2
            parent = self._stack[parent_index]
            if text.rstrip().endswith((":", "\u2014", "\u2013", "-")):
                # "require that individual to-" resumes the sentence and opens a list of its own:
                # the words close the item above (trailing_text, so the word order is the printed
                # one) and the list that follows hangs off the REAL parent, not off a unit of its own.
                siblings = self._children(parent.node)
                del self._stack[parent_index + 1:]
                if siblings:
                    self._close_with(siblings[-1], text)
                    self._attach_amendments_to(siblings[-1], item.amendments)
                else:
                    self._append_to(parent.node, text, item.amendments)
            else:
                self._close_with(parent.node, text)
                self._attach_amendments_to(parent.node, item.amendments)
            return
        if deeper and text[:1] not in _QUOTE_STARTS and not _DEF_RE.match(text):
            # A new sentence after a list that nothing leads into: it closes the whole paragraph.
            del self._stack[1:]
            self._close_with(base.node, text)
            self._attach_amendments_to(base.node, item.amendments)
            return
        if not deeper and text[:1].islower() and not self._children(base.node) and not base.node.trailing_text:
            # "...an application under paragraph (1)" / "by making -" : the rest of the paragraph's own
            # sentence, which the source prints as a line of its own
            self._append_to(base.node, text, item.amendments)
            return
        parent = base if (deeper and not text[:1].islower()) else self._stack[-1]
        if deeper:
            del self._stack[1:]
        new = self._new_point(parent, "", text, item.amendments)
        # A definition-style block parents the points that follow it.
        new.kind = ""
        new.depth = parent.depth + 0.5 if parent.depth else 1.5
        self._stack.append(new)

    def _feed_marker(self, item: Item, marker):
        key = marker.group(1)
        text = item.text[marker.end():]
        # "(2) (a) ...": two markers on one line open two levels.
        again = MARKER_RE.match(text) if text else None
        if not self._stack and kinds_of(key) != ["num"]:
            self._stack.append(self._new_paragraph("", "", []))
        resolved = self._resolve(key)
        if resolved is None:
            self.warnings.append(f"{self.article_label}: unplaceable marker ({key}) in {item.text[:60]!r}")
            self._feed_plain(item)
            return
        kind, keep, parent_index = resolved
        if kind == "num":
            del self._stack[:]
            entry = self._new_paragraph(key, "" if again else text, item.amendments)
            entry.kind = "num"
            self._stack.append(entry)
            if again:
                self._feed_marker(Item(text, indent=item.indent), again)
            return
        del self._stack[keep:]
        parent = self._stack[parent_index] if 0 <= parent_index < len(self._stack) else self._stack[-1]
        new = self._new_point(parent, key, "" if again else text, item.amendments)
        new.kind, new.depth = kind, DEPTH[kind]
        self._stack.append(new)
        if again:
            self._feed_marker(Item(text, indent=item.indent), again)


def _mark_omitted(node):
    """A provision the source prints as "(1) [...]" (repealed, the text gone) is an empty shell
    with an amendment note. Say so, in the LRC's own words, instead of serving an empty text."""
    children = node.points if isinstance(node, Paragraph) else node.sub_points
    for child in children:
        _mark_omitted(child)
    if not node.text.strip() and not children and not node.trailing_text.strip() and node.amendments:
        node.text = OMITTED


def build(article_id: str, article_label: str, items: list[Item]):
    """(paragraphs, article_amendments, warnings, gaps) for one provision."""
    builder = Builder(article_id, article_label)
    builder.feed(items)
    for paragraph in builder.paragraphs:
        _mark_omitted(paragraph)
    return builder.paragraphs, builder.article_amendments, builder.warnings, builder.gaps


# --------------------------------------------------------------------------- schedule items

SCHEDULE_MARKER_RE = re.compile(r"^(?:([0-9]+[A-Z]{0,3})\.\s+|\(([0-9]+[A-Z]{0,3}|[a-z]{1,4}|[A-Z]{1,4})\)\s*)")
_SCHEDULE_DEPTH = {"dot": 1, "text": 0, "num": 2, "alpha": 3, "roman": 4, "Alpha": 5, "Roman": 6}


def schedule_key(text: str) -> str:
    """The printed marker a flat schedule line opens with ("3." or "(a)"), without its punctuation."""
    m = SCHEDULE_MARKER_RE.match(text)
    return (m.group(1) or m.group(2)) if m else ""


def nest_schedule_items(points: list, id_prefix: str, label: str, counter: list) -> list:
    """Turn a schedule part's flat lines into a tree.

    A schedule prints "3. Execution of payment transactions ..." and then "(a)", "(b)", "(c)" as
    separate lines. Those are the sub-paragraphs of 3: they are nested under it (label "Schedule,
    paragraph 3(a)") rather than served as siblings that all read "paragraph a". A "(a)" has a
    parent only where one can be named: a numbered paragraph or sub-paragraph, or a line ending in a
    colon ("[Include the following information:"); otherwise it stays where it is. The printed marker
    is taken out of the text and kept as the key. A paragraph printed "2. (1) text" keeps its "(1)"
    in the text, and the lines "(2)", "(3)" after it are its sub-paragraphs (`paragraph 2(2)`), so
    the numbering that restarts in every paragraph never collides; the letters under its "(1)" are
    cited `paragraph 2(1)(a)`. Lower-case words after a list close the item above it (trailing_text).
    A line that opens with an opening quote after a line ending in a colon is the text that line
    introduces ("At the end, insert the following:"), and stays with it. Top-level ids run
    `<prefix>-i<n>` on the shared `counter`; children take their parent's id plus their key.
    """
    top: list = []
    stack: list = []  # [(kind, key, point)]
    last = None
    newest = None  # the point created last, at any depth
    quotes = 0
    for point in points:
        if newest is not None and not point.key and CONNECTOR_RE.match(point.text):
            newest.text = f"{newest.text} {point.text}".strip()  # "or" between two alternatives
            continue
        m = SCHEDULE_MARKER_RE.match(point.text) if point.key else None
        if m:
            point.text = point.text[m.end():].strip()
        if (
            not point.key and not m and point.text[:1].islower() and len(stack) >= 2
            and not point.text.startswith(OPEN_QUOTE)
        ):
            # "and a fee ... shall not be considered ...": closing words after a list belong to the item
            # that owns the list, not to a unit of their own
            owner = stack[-2][2]
            if stack[-2][0] == "dot" and owner.text.startswith("(1)") and owner.sub_points:
                # the words close the list under the paragraph's own "(1)", which is not a unit: they
                # follow the last item of that list, before the "(2)" that comes next
                owner = owner.sub_points[-1]
            owner.trailing_text = f"{owner.trailing_text} {point.text}".strip()
            owner.amendments.extend(point.amendments)
            continue
        kinds = ["dot"] if (m and m.group(1)) else (kinds_of(point.key) if m else [])
        parent, kind = None, None
        if kinds and kinds != ["dot"]:
            for index in range(len(stack) - 1, -1, -1):
                entry = stack[index]
                hit = next((k for k in kinds if entry[0] == k and _follows(k, entry[1], point.key)), None)
                if hit:
                    parent, kind = (stack[index - 1][2] if index else None), hit
                    del stack[index:]
                    break
            else:
                if (
                    "num" in kinds and stack and stack[0][0] == "dot" and stack[0][2].text.startswith("(1)")
                    and point.key != "1"
                ):
                    # "(2)" after "2. (1) ...": the next sub-paragraph of that numbered paragraph
                    parent, kind = stack[0][2], "num"
                    del stack[1:]
                for k in kinds:
                    if parent is not None:
                        break
                    if not stack or not _is_first(k, point.key) or _SCHEDULE_DEPTH[k] <= _SCHEDULE_DEPTH[stack[-1][0]]:
                        continue
                    lead = stack[-1]
                    if (
                        lead[0] in ("dot", "num")
                        or lead[2].text.rstrip().endswith((":", "\u2014", "\u2013", "-"))
                        or lead[2].sub_points
                    ):
                        parent, kind = lead[2], k
                        break
        if kind is None and kinds:
            kind = kinds[0]
            stack.clear()
        if parent is None and last is not None and not kinds and point.text.startswith(OPEN_QUOTE) \
                and last.text.rstrip().endswith(":"):
            quotes += 1
            point.id = f"{last.id}-q{quotes}"
            point.label = f"{last.label}, quoted text {quotes}"
            last.sub_points.append(point)
            newest = point
            continue
        if parent is None:
            counter[0] += 1
            point.id = f"{id_prefix}-i{counter[0]}"
            if point.label == label:  # a row that was labelled by the caller keeps its label
                point.label = f"{label}, paragraph {point.key}" if point.key else f"{label}, text block {counter[0]}"
                if (
                    not point.key and " | " not in point.text and len(point.text) <= 100
                    and not point.text.rstrip().endswith((".", ";", ":", ",", "\u2014"))
                ):
                    point.label = f"{label}, heading \u201c{point.text}\u201d"  # a sub-heading, cited by its words
            top.append(point)
            newest = point
            quotes = 0
            last = point
            stack = [(kind or "text", point.key, point)]
        else:
            point.id = f"{parent.id}-{point.key}"
            # letters under an unbracketed paragraph that opens "(1)" are the letters of that (1)
            implicit = "(1)" if (parent.key and kind != "num" and parent.text.startswith("(1)")
                                 and not any(c.key == "1" for c in parent.sub_points)
                                 and SCHEDULE_MARKER_RE.match(parent.text)) else ""
            point.label = (f"{parent.label}{implicit}({point.key})" if parent.key
                           else f"{parent.label}, paragraph ({point.key})")
            parent.sub_points.append(point)
            newest = point
            stack.append((kind, point.key, point))
    return top
