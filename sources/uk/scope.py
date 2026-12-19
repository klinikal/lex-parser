"""Where a UK definition applies, read from the definition's own wording.

A defined term is instrument-wide unless its text says otherwise. UK drafting
says otherwise constantly: "For the purposes of paragraph (4) “account”
includes ...", "In this regulation “the register” means ...", "In this Part ...".
common.tagging tags a term wherever its words appear, so without a scope the
glossary entry for "account" (defined for reg 10(4) alone) tags every "account"
in the instrument.

`definition_scope` returns the ids of the provisions the definition covers, or
an empty tuple for "no restriction found". An id covers itself and everything
whose id starts with "<id>-" (units nest by id: regulation-10-3-c-i sits under
regulation-10-3-c). Only wording that positively names a scope is read:

  * "this regulation / section / article / Part / Chapter / Schedule / paragraph"
  * "for this purpose" / "for these purposes" (the innermost provision)
  * "for the purposes of / in paragraph (4)"; a run such as "paragraphs (5) and
    (6)", "(2), (3) and (4)" or "(2) to (4)" scopes to every one named
  * "for the purposes of / in regulation 35(1)", "regulations 35 and 36" (same
    instrument only; a range or a mixed run is left instrument-wide)
  * "for the purposes of / in Part 9 [of these Regulations]"
  * an inline label, “(the register)” or “(the third party)”, which by drafting
    convention names something for the provision it appears in

"In these Regulations" is instrument-wide. An exclusion ("except in
regulation 31(4)", "except in Part 8 and Schedule 5") cannot be expressed as an
inclusion list, so it is left instrument-wide, except "except in paragraph (n)",
which still places the definition in its own regulation. If a named provision is
not an id of this document, the scope is dropped rather than guessed.
"""

import re

from sources.uk.amendments import lead_and_trailing_text, text_of

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"

_LEVELS = ("P1", "P2", "P3", "P4", "P5")
_PROVISION_TAGS = {f"{NS}{level}" for level in _LEVELS}
_LIST_TAGS = {f"{NS}OrderedList", f"{NS}UnorderedList"}

_THIS_RE = re.compile(
    r"\b(?:for the purposes? of|in)\s+(?:this|these)\s+"
    r"(regulation|section|article|Part|Chapter|Schedule|paragraph|Regulations|Act)\b"
    r"|\bfor\s+(?:this|these)\s+purposes?\b",
    re.IGNORECASE,
)
_ITEM = r"(?:\(\s*\w+\s*\))+"
_SEP = r"(?:\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or|to)\s+)"
_PATH = rf"((?:\(\s*\w+\s*\))+)"
_PATHS = rf"({_ITEM}(?:{_SEP}{_ITEM})*)"
_NUM = r"\d+[A-Z]*"
_NUMS = rf"({_NUM}(?:{_SEP}{_NUM})*)"
_PARAGRAPH_RE = re.compile(
    rf"\b(?:for the purposes? of|in)\s+paragraphs?\s+{_PATHS}", re.IGNORECASE
)
_REGULATION_RE = re.compile(
    rf"\bfor the purposes? of\s+(regulation|section|article)s?\s+{_NUMS}\s*{_PATH}?", re.IGNORECASE
)
_PART_RE = re.compile(
    r"\b(?:for the purposes? of|in)\s+Part\s+(\d+[A-Z]*)(\s+of\s+these\s+Regulations)?", re.IGNORECASE
)
# Words right after a named provision that show it belongs to ANOTHER instrument.
_FOREIGN_TAIL_RE = re.compile(r"^[^.;]{0,50}?\bof\s+(?!these\b|this\b)", re.IGNORECASE)
_EXCEPT_RE = re.compile(r"(?:except|other than|save)\s*(?:in|for)?\s*$", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


def _ancestors(element, parents):
    node = parents.get(id(element))
    while node is not None:
        yield node
        node = parents.get(id(node))


def _intro_text(provision, commentaries) -> str:
    """The provision's own words before its first list or nested provision:
    for reg 3(1) just "In these Regulations—", not the 13,000 characters of
    definitions that follow it (each of which has a scope of its own)."""
    parts = []
    for para in provision:
        if not para.tag.endswith(tuple(f"{level}para" for level in _LEVELS)):
            continue
        for child in para:
            if child.tag in _LIST_TAGS or child.tag in _PROVISION_TAGS:
                return " ".join(parts)
            text, _ = text_of(child, commentaries)
            if text:
                parts.append(text)
    return " ".join(parts)


def _outermost_list_item(term_element, parents):
    item = None
    for node in _ancestors(term_element, parents):
        if node.tag in _PROVISION_TAGS:
            break
        if node.tag == f"{NS}ListItem":
            item = node
    return item


def _windows(term_element, parents, commentaries, term=None):
    """Texts to search for a scope phrase, nearest first: the list item or
    sentence holding the term (cut shortly after the term: a scope phrase
    further on, "... under this Part", is part of what is defined, not a limit
    on it), then the lead-in of each enclosing provision."""
    term = term or " ".join("".join(term_element.itertext()).split())
    own = None
    item = _outermost_list_item(term_element, parents)
    if item is not None:
        own = text_of(item, commentaries)[0]
    else:
        nodes = [term_element, *_ancestors(term_element, parents)]
        for node in nodes:
            if node.tag == f"{NS}Text":
                own = text_of(node, commentaries)[0]
                break
            if node.tag in _PROVISION_TAGS:
                break
    if own:
        at = own.find(term)
        yield own[: at + len(term) + 60] if at >= 0 else own
    for node in _ancestors(term_element, parents):
        if node.tag in _PROVISION_TAGS:
            intro = _intro_text(node, commentaries)
            if intro:
                yield intro


def _is_inline_label(term_element, parents) -> bool:
    """`... a register (“the register”) of ...`: a name given in parentheses."""
    parent = parents.get(id(term_element))
    if parent is None:
        return False
    siblings = list(parent)
    i = next(k for k, c in enumerate(siblings) if c is term_element)
    before = (parent.text if i == 0 else siblings[i - 1].tail) or ""
    after = term_element.tail or ""
    return bool(re.search(r"\(\s*[“\"‘]\s*$", before) and re.match(r"\s*[”\"’]\s*\)", after))


def _own_ids(root):
    return {e.get("id") for e in root.iter() if e.get("id")}


class ScopeResolver:
    """Resolves definition scopes against one document (built once, used per Term)."""

    def __init__(self, root, parents, commentaries):
        self.root = root
        self.parents = parents
        self.commentaries = commentaries
        self.ids = _own_ids(root)
        self.parts = {}
        for part in root.iter(f"{NS}Part"):
            number = part.find(f"{NS}Number")
            if number is not None and part.get("id"):
                key = _WS_RE.sub(" ", "".join(number.itertext())).strip().upper()
                self.parts.setdefault(key, part)

    def _enclosing(self, term_element, tag):
        for node in _ancestors(term_element, self.parents):
            if node.tag == f"{NS}{tag}":
                return node
        return None

    def _provision_ids(self, container):
        return tuple(sorted(e.get("id") for e in container.iter(f"{NS}P1") if e.get("id")))

    def _from_this(self, kind, term_element):
        kind = (kind or "purpose").lower()
        if kind in ("regulations", "act"):
            return ()
        if kind in ("regulation", "section", "article"):
            p1 = self._enclosing(term_element, "P1")
            return (p1.get("id"),) if p1 is not None and p1.get("id") else ()
        if kind in ("part", "chapter"):
            container = self._enclosing(term_element, kind.capitalize())
            return self._provision_ids(container) if container is not None else ()
        if kind == "schedule":
            schedule = self._enclosing(term_element, "Schedule")
            return (schedule.get("id"),) if schedule is not None and schedule.get("id") else ()
        if kind == "paragraph":
            in_schedule = self._enclosing(term_element, "Schedule") is not None
            for node in _ancestors(term_element, self.parents):
                if node.tag == f"{NS}P1" if in_schedule else node.tag == f"{NS}P2":
                    return (node.get("id"),) if node.get("id") else ()
            p1 = self._enclosing(term_element, "P1")
            return (p1.get("id"),) if p1 is not None and p1.get("id") else ()
        # "for this purpose" / "for these purposes": the provision the words sit in
        for node in _ancestors(term_element, self.parents):
            if node.tag in _PROVISION_TAGS and node.get("id"):
                return (node.get("id"),)
        return ()

    def _from_paths(self, base_id, text):
        """Every provision named in a run such as "(5) and (6)", "(2), (3) and
        (4)" or "(2) to (4)". A range is expanded only when its ends are single
        numbers or letters; anything else, or any member that is not an id of
        this document, gives () (instrument-wide) rather than a wrong narrowing."""
        parts = re.split(_SEP, text)
        seps = re.findall(_SEP, text)
        out = []
        for i, part in enumerate(parts):
            if i and seps[i - 1].strip() == "to":
                start = re.findall(r"\(\s*(\w+)\s*\)", parts[i - 1])
                end = re.findall(r"\(\s*(\w+)\s*\)", part)
                if len(start) != 1 or len(end) != 1:
                    return ()
                a, b = start[0], end[0]
                if a.isdigit() and b.isdigit() and int(a) < int(b):
                    mids = [str(n) for n in range(int(a) + 1, int(b) + 1)]
                elif len(a) == len(b) == 1 and a.isalpha() and a < b:
                    mids = [chr(c) for c in range(ord(a) + 1, ord(b) + 1)]
                else:
                    return ()
                out.extend(f"({m})" for m in mids)
            else:
                out.append(part)
        found = []
        for item in out:
            scope = self._from_path(base_id, item)
            if not scope:
                return ()
            found.extend(scope)
        return tuple(found)

    def _from_path(self, base_id, path):
        suffix = "-".join(re.findall(r"\(\s*(\w+)\s*\)", path))
        candidate = f"{base_id}-{suffix}"
        return (candidate,) if candidate in self.ids else ()

    def resolve(self, term_element, term=None, label=True) -> tuple[str, ...]:
        p1 = self._enclosing(term_element, "P1")
        for window in _windows(term_element, self.parents, self.commentaries, term):
            found = self._search(window, term_element, p1)
            if found is not None:
                return found
        if label and p1 is not None and p1.get("id") and _is_inline_label(term_element, self.parents):
            return (p1.get("id"),)
        return ()

    def _search(self, window, term_element, p1):
        """The scope a phrase in `window` gives, () if it says "instrument-wide"
        or cannot be resolved, None if the window names no scope."""
        for match in _THIS_RE.finditer(window):
            if _EXCEPT_RE.search(window[: match.start()]):
                continue
            return self._from_this(match.group(1), term_element)
        for match in _PARAGRAPH_RE.finditer(window):
            tail = window[match.end():]
            if _FOREIGN_TAIL_RE.match(tail) or p1 is None or not p1.get("id"):
                continue
            if _EXCEPT_RE.search(window[: match.start()]):
                return (p1.get("id"),)  # "except in paragraph (10)": the definition's own regulation
            scope = self._from_paths(p1.get("id"), match.group(1))
            if scope:
                return scope
        for match in _REGULATION_RE.finditer(window):
            if _FOREIGN_TAIL_RE.match(window[match.end():]) or _EXCEPT_RE.search(window[: match.start()]):
                continue
            nums = re.split(_SEP, match.group(2))
            if len(nums) > 1:
                if any(sep.strip() == "to" for sep in re.findall(_SEP, match.group(2))) or match.group(3):
                    return ()  # a range, or a path on a list: not read reliably
                bases = [f"{match.group(1).lower()}-{n}" for n in nums]
                return tuple(bases) if all(b in self.ids for b in bases) else ()
            base = f"{match.group(1).lower()}-{nums[0]}"
            if base not in self.ids:
                continue
            if re.match(rf"\s*{_SEP}\d", window[match.end():]):
                return ()  # "35(1) and 36": the run is not one reference
            return self._from_path(base, match.group(3)) if match.group(3) else (base,)
        for match in _PART_RE.finditer(window):
            if _EXCEPT_RE.search(window[: match.start()]) or (
                _FOREIGN_TAIL_RE.match(window[match.end():]) and not match.group(2)
            ):
                continue
            part = self.parts.get(f"PART {match.group(1).upper()}")
            if part is not None:
                return self._provision_ids(part)
        return None
