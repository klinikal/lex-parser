"""Amendment provenance for the LRC's revised Acts.

Revised XML brackets amended wording with processing instructions:

    <?change id="101764" type="addition" mark="start"?> ... <?change id="101764" type="addition" mark="end"?>
    <?change id="105642" type="repeal" style="block"?>        (a repeal leaves a marker, no text)

and explains every change id in a "f-note" annotation:

    <div class="f-note 101764"><p>Inserted (25.05.2018) by <i>Data Protection Act 2018</i> (7/2018), s. 213(a).</p></div>

(one note may list several ids: class="f-note 111119 111120"). The text of a unit is the
consolidated wording with the markers removed; provenance lives in `amendments`, as for UK.
The other annotation kinds (c-notes: modifications that do not alter text; e-notes: editorial
notes) are commentary, not amendments, and are not read.
"""

import re

from common.schema import Amendment

_ATTR_RE = re.compile(r'(\w+)="([^"]*)"')
_TYPE = {"addition": "addition", "subs": "substitution", "repeal": "repeal"}

# The f-note's own words are the better witness of what happened to the text: the LRC's change
# marker type is sometimes the opposite ("subs" on text the note says was inserted). The first
# verb of the note decides ("Substituted Deleted (...)" is a substitution, "Substituted and
# inserted" too); the marker's type is the fallback when the note names no verb.
_NOTE_VERB_RE = re.compile(r"^\s*(Inserted|Substituted|Deleted|Repealed|Revoked|Omitted)\b", re.IGNORECASE)
_VERB_TYPE = {
    "inserted": "addition", "substituted": "substitution",
    "deleted": "repeal", "repealed": "repeal", "revoked": "repeal", "omitted": "repeal",
}


def note_type(note: str):
    """The amendment type the note's leading verb names, else None."""
    match = _NOTE_VERB_RE.match(note or "")
    return _VERB_TYPE[match.group(1).lower()] if match else None


def parse_pi(data: str):
    """(id, type, mark) for a <?change ...?>, else None. Other PIs ("source") are ignored."""
    if not data.startswith("change"):
        return None
    attrs = dict(_ATTR_RE.findall(data))
    change_id, kind = attrs.get("id"), attrs.get("type")
    if not change_id or kind not in _TYPE:
        raise NotImplementedError(f"unrecognised change marker <?{data.strip()}?>")
    mark = attrs.get("mark") or ("point" if kind == "repeal" else "")
    if mark not in ("start", "end", "point"):
        raise NotImplementedError(f"change marker without a start/end mark: <?{data.strip()}?>")
    return change_id, kind, mark


def build_note_index(root) -> dict[str, str]:
    """change id -> the text of the f-note that explains it."""
    from sources.ie.xmlact import render  # local: xmlact imports this module

    index: dict[str, str] = {}
    for div in root.iter("div"):
        classes = (div.get("class") or "").split()
        if not classes or classes[0] != "f-note":
            continue
        text = " ".join(render(p).text for p in div.findall("p"))
        for change_id in classes[1:]:
            index[change_id] = text.strip()
    return index


class ChangeTracker:
    """Which changes are open at a point in the document, in document order."""

    def __init__(self, notes):
        self.notes = notes
        self._open: dict[str, str] = {}
        self.disagreements: dict[str, tuple[str, str]] = {}  # change id -> (marker type, note type)

    def _amendment(self, change_id, kind):
        note = self.notes.get(change_id, "")
        marker_type = _TYPE[kind]
        kind_from_note = note_type(note)
        if kind_from_note and kind_from_note != marker_type:
            self.disagreements[change_id] = (marker_type, kind_from_note)
        return Amendment(type=kind_from_note or marker_type, ref=change_id, note=note)

    def open_amendments(self):
        return [self._amendment(i, k) for i, k in self._open.items()]

    def apply(self, event):
        """A marker outside a paragraph: returns the amendments it newly attaches."""
        if not event:
            return []
        change_id, kind, mark = event
        if mark == "start":
            self._open[change_id] = kind
            return [self._amendment(change_id, kind)]
        if mark == "end":
            self._open.pop(change_id, None)
            return []
        return [self._amendment(change_id, kind)]  # a repeal marker

    def apply_all(self, events):
        for event in events:
            self.apply(event)

    def cover(self, events):
        """Amendments touching one paragraph: changes open at its start, started inside it,
        and repeal markers inside it. Closes any that end inside it."""
        found: dict[str, Amendment] = {i: self._amendment(i, k) for i, k in self._open.items()}
        for change_id, kind, mark in events:
            if mark in ("start", "point"):
                found.setdefault(change_id, self._amendment(change_id, kind))
            if mark == "start":
                self._open[change_id] = kind
            elif mark == "end":
                self._open.pop(change_id, None)
        return list(found.values())
