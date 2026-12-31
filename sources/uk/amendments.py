"""Text extraction for CLML, with amendment provenance.

EVERY text read in sources.uk goes through this module. clml.py owns
structure and must never call itertext() on a provision itself. Routing all
extraction through one place is deliberate: it makes it structurally
impossible for a code path to lose amendment provenance by forgetting to
look for it.

CLML publishes *consolidated* text — the law as it currently stands — with
the changed spans wrapped inline:

    <Text>a person acting for an
      <Substitution CommentaryRef="key-abc">authorised payment institution</Substitution>
      in the provision of payment services</Text>

The wrapper content IS the operative text and must be kept; the wrapper
itself must not appear in the output. The CommentaryRef resolves against the
document's <Commentaries> block to prose describing what changed and when.
"""

import re
from contextlib import contextmanager

from common.schema import Amendment

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"

_WHITESPACE_RE = re.compile(r"\s+")

# The three inline amendment wrappers. The map is also the type vocabulary
# written into Amendment.type.
_WRAPPERS = {
    "Addition": "addition",
    "Substitution": "substitution",
    "Repeal": "repeal",
}

_WRAPPER_TAGS = {f"{NS}{tag}" for tag in _WRAPPERS}

# Provision elements — a direct child with one of these tags is nested law,
# not lead/trailing text of its parent. Anything else (Text, BlockAmendment,
# AppendText, Tabular, OrderedList, UnorderedList, ...) is prose belonging to
# the parent and must not be dropped.
_PROVISION_TAGS = {f"{NS}{level}" for level in ("P1", "P2", "P3", "P4", "P5")}
_PROVISION_LOCALNAMES = {"P1", "P2", "P3", "P4", "P5"}

# A literal <Tabular>'s inner XHTML table cells (td/th — matched by local
# name since real documents use both bare and xhtml:-prefixed forms of the
# identical namespace, same as sources.uk.clml's own table handling). Plain
# itertext() glues adjacent cells with no separator ("Payment
# servicesInitial capital..."), the same class of bug as the Pnumber-gluing
# fix above. ACCEPTED LIMITATION: this flattens row/column structure into
# " | "-separated reading text — real, but not machine-tabular; a consumer
# needing actual rows/columns should use Annex.data_table instead (built
# from the same <Tabular> shape in sources.uk.clml, for tables with no
# enclosing provision).
_TABLE_CELL_LOCALNAMES = {"td", "th"}

# A plain <ListItem> (inside <OrderedList>/<UnorderedList>, e.g. a schedule's
# bare list of names with no numbering markup of its own — real: the Money
# Laundering Regulations' Schedule 1, "Professional Bodies") has the same
# no-separator gluing hazard as a table cell. Kept as a distinct separator
# from table cells (below) so a reader/agent can tell a flattened list from
# a flattened table by the punctuation alone.
_LIST_ITEM_LOCALNAMES = {"ListItem"}


def _clean(text: str) -> str:
    """Collapse whitespace runs without gluing adjacent words together.

    Same reasoning as common.schema.clean_text: CLML indents its markup, so
    a naive strip-then-join runs the last word of one node into the first
    word of the next.
    """
    return _WHITESPACE_RE.sub(" ", text).strip()


class CommentaryIndex(dict):
    """`{commentary id: prose}` that also remembers which changes the source
    marks as enacted but not yet fully in force.

    `pending_substitutions` holds the SubstitutionRef of every
    <Repeal RetainText="true" SubstitutionRef="...">: CLML's way of saying "this
    text is repealed/substituted, but is retained because the change is not
    (fully) in force". The replacement text carries that id as the ChangeId of
    its <Addition>, which is how the two halves of such a pair are recognised
    (see sources.uk.clml.provision_status).
    """

    pending_substitutions: frozenset = frozenset()
    # Refs that name no <Commentary>, every occurrence of which is an amendment wrapper nested inside
    # another wrapper whose own ref resolves (see _dangling_nested_refs). Tolerated and reported.
    dangling_nested: frozenset = frozenset()


def _dangling_nested_refs(root, known) -> frozenset:
    """CommentaryRef values on <Addition>/<Substitution>/<Repeal> that resolve to no <Commentary>
    but only ever sit inside an enclosing wrapper whose ref does resolve. The publisher drops the
    note of an inner change (ukpga/2002/29 s 195S(1)(c)); the outer note still cites the change.
    A dangling ref anywhere else is not in this set, so it still fails."""
    nested, bare = set(), set()

    def walk(element, covered):
        ref = element.get("CommentaryRef") if element.tag in _WRAPPER_TAGS else None
        if ref and ref not in known:
            (nested if covered else bare).add(ref)
        inside = covered or bool(ref and ref in known)
        for child in element:
            walk(child, inside)

    walk(root, False)
    return frozenset(nested - bare)


def build_commentary_index(root) -> CommentaryIndex:
    """Map each <Commentary id> to its prose, for CommentaryRef resolution.

    Side effect: also runs mark_nested_replacements(root), which sets `nested-pending` on tree elements."""
    index = CommentaryIndex()
    index.pending_substitutions = frozenset(
        repeal.get("SubstitutionRef")
        for repeal in root.iter(f"{NS}Repeal")
        if repeal.get("RetainText") == "true" and repeal.get("SubstitutionRef")
    )
    for commentary in root.iter(f"{NS}Commentary"):
        ref = commentary.get("id")
        if ref:
            index[ref] = _clean("".join(commentary.itertext()))
    index.dangling_nested = _dangling_nested_refs(root, index)
    mark_nested_replacements(root)
    return index


# The kind of change a commentary note itself reports, from the verb that
# opens it ("Words in reg. 3(1) inserted (10.1.2020) by ...", "Reg. 22 omitted
# ..."). CLML's wrapper element says how the text is MARKED, not what happened:
# a <Repeal RetainText="true"> around text that a note says is "substituted"
# is a substitution (reg 54(1A)), so the note's verb wins where there is one.
_NOTE_VERB_RE = re.compile(r"\b(inserted|added|substituted|omitted|revoked|repealed)\b", re.IGNORECASE)
_NOTE_VERB_TYPES = {
    "inserted": "addition",
    "added": "addition",
    "substituted": "substitution",
    "omitted": "repeal",
    "revoked": "repeal",
    "repealed": "repeal",
}

# A commentary reference that is NOT inside an <Addition>/<Substitution>/
# <Repeal> wrapper is a bare <CommentaryRef Ref="..."/> marker. Most are
# footnotes citing a source or an Act (not changes to this text), but two
# kinds report a change and used to be dropped: an omission ("Reg. 22 omitted
# (31.12.2020) by virtue of ...", the only trace of why a provision is dot
# fill) and a modification ("Regs. 74-74C applied (with modifications)").
# Only a note that opens with a provision reference and carries such a verb
# counts, so a footnote that merely mentions a repealed Act does not.
_NOTE_SUBJECT_RE = re.compile(
    r"^(?:Words?\b|Reg(?:ulation)?s?\.?\b|Sch(?:edule)?s?\.?\b|Pts?\.|Parts?\b|Art(?:icle)?s?\.?\b|"
    r"Paras?\.|S(?:ection)?s?\.|Ch(?:apter)?s?\.?\b)"
)
_NOTE_MODIFICATION_RE = re.compile(r"applied \(with modifications\)|power to modify", re.IGNORECASE)


def amendment_type(note: str, wrapper_type: str) -> str:
    """The type of change `note` reports, falling back to the wrapper's own."""
    match = _NOTE_VERB_RE.search(note[:160])
    return _NOTE_VERB_TYPES[match.group(1).lower()] if match else wrapper_type


def _bare_note_type(note: str) -> str | None:
    """The type of a bare-marker note that reports a change to this text, else None."""
    if not _NOTE_SUBJECT_RE.match(note):
        return None
    if _NOTE_MODIFICATION_RE.search(note[:160]):
        return "modification"
    match = _NOTE_VERB_RE.search(note[:160])
    if match and _NOTE_VERB_TYPES[match.group(1).lower()] == "repeal":
        return "repeal"
    return None


def _collect_amendments(element, commentaries, found):
    """Record every amendment wrapper at or below `element`, deduplicated.

    `found` is a dict keyed by (amendment type, CommentaryRef) so one
    commentary covering several wrappers of the same type in the same
    provision is cited once, not once per wrapper. The type is the one the
    note itself reports (see amendment_type), so a commentary attached to both
    a <Repeal> and an <Addition> wrapper of one substitution is cited once, as
    a substitution; a ref shared by genuinely different changes still yields
    one Amendment per type.

    Bare <CommentaryRef Ref=...> markers that report an omission or a
    modification are recorded too (see _bare_note_type).
    """
    for wrapper_tag, wrapper_type in _WRAPPERS.items():
        for wrapper in element.iter(f"{NS}{wrapper_tag}"):
            ref = wrapper.get("CommentaryRef")
            if not ref:
                continue
            if ref not in commentaries:
                if ref in getattr(commentaries, "dangling_nested", ()):
                    continue  # recorded on the document (unresolved_commentary_refs); no note to cite
                raise KeyError(
                    f"CommentaryRef {ref!r} on a <{wrapper_tag}> does not resolve "
                    "to any <Commentary> in this document"
                )
            kind = amendment_type(commentaries[ref], wrapper_type)
            if (kind, ref) not in found:
                found[(kind, ref)] = Amendment(type=kind, ref=ref, note=commentaries[ref])
    for marker in element.iter(f"{NS}CommentaryRef"):
        ref = marker.get("Ref")
        if not ref or ref not in commentaries:
            continue
        kind = _bare_note_type(commentaries[ref])
        if kind and (kind, ref) not in found:
            found[(kind, ref)] = Amendment(type=kind, ref=ref, note=commentaries[ref])


def number_amendments(element, commentaries) -> list[Amendment]:
    """Amendments marked on a provision's own <Pnumber> (or <Number>): an
    omission is flagged there, not in the text (reg 22 has only dots in its
    text; the note "Reg. 22 omitted" sits on its number)."""
    found: dict[tuple[str, str], Amendment] = {}
    for tag in ("Pnumber", "Number"):
        number = element.find(f"{NS}{tag}")
        if number is not None:
            _collect_amendments(number, commentaries, found)
    return list(found.values())


def merge_amendments(*groups) -> list[Amendment]:
    """Concatenate amendment lists, keeping the first of each (type, ref)."""
    seen, merged = set(), []
    for group in groups:
        for amendment in group:
            if (amendment.type, amendment.ref) not in seen:
                seen.add((amendment.type, amendment.ref))
                merged.append(amendment)
    return merged


# The two wrappers that hold quoted/substituted material with no provision
# markup of their own (BlockAmendment quoting just a bare <P1para>, not a
# full numbered provision; AppendText, a closing quoted fragment).
_WRAPPER_LOCALNAMES = {"BlockAmendment", "AppendText"}

# A fragment already ending in one of these has already been terminated by
# the source itself — real: an <OrderedList> item's own printed text is
# "...special administration; or;" (both the "or" connector AND its own
# trailing ";" are in the source). Appending our own separator on top would
# double it ("; or;;"). Checked in order — the plain-separator case first,
# since it also matches "; or;"/"; and;" as a substring of themselves.
_ALREADY_TERMINATED_RE = re.compile(r"(;|\|)\s*$|;\s*(or|and)\s*$", re.IGNORECASE)

# A <ListItem>'s own printed text can also already end in "." or "," (real:
# Companies Act 2006 s.1(1), "...this Act)."), not just ";" — appending our
# ";" separator on top of THAT doubles it into ".;"/",;". Wider
# than _ALREADY_TERMINATED_RE above (which is also used for the table-cell
# "|" separator, where a source "." must NOT suppress the pipe — it isn't a
# doubled-punctuation hazard there).
_LIST_ITEM_ALREADY_TERMINATED_RE = re.compile(r"[.,;:]\s*$|;\s*(or|and)\s*$", re.IGNORECASE)


# Punctuation that always attaches to whatever precedes it — a closing
# bracket/quote or sentence punctuation never gets a forced space inserted
# before it, even when the preceding fragment ends in a letter. Real:
# "<Substitution>United Kingdom</Substitution>." (EMR reg 6(4)(b)) — the
# Substitution's rendered text ends in a letter, its tail is a bare ".",
# and forcing a space there would turn "Kingdom." into "Kingdom ." (a word
# the source never contains — exactly the invention invariant 6a checks
# for). A comma/semicolon is deliberately included here too: it must not
# get a space added BEFORE it, even though — per the next fragment's own
# rule below — text immediately AFTER one still needs a space. An em dash
# is included too — real: "...modifications<Strong>—</Strong>" (EMR
# Schedule 3 para 3) prints as "modifications—", never "modifications —" —
# but deliberately NOT in _ATTACHES_TO_FOLLOWING below: "substituted—"
# immediately followed by a <BlockAmendment> DOES need the space after it
# that was fixed before this round ("substituted— provided...").
_ATTACHES_TO_PRECEDING = set(").,;:!?”’\"'—")

# The mirror case: an opening bracket/quote always attaches to whatever
# FOLLOWS it — real: "(“the foreign provisions”)" (EMR reg 6(8)(b)) is one
# <Text> node's "(" immediately followed by a <Term>-wrapped "“the foreign
# provisions”", with the "(" and opening “ meant to sit hard against the
# word with no space. Checked on the PREVIOUS fragment's last character,
# same way _ATTACHES_TO_PRECEDING is checked on the next fragment's first.
_ATTACHES_TO_FOLLOWING = set("(“‘\"'")

# A repealed-text placeholder — real: "<ListItem>...</ListItem>" (MLR
# Schedule 3ZA, EMR Schedule 3) prints literally as three dots with nothing
# else. A single "." attaches to whatever precedes it (see
# _ATTACHES_TO_PRECEDING above), but a RUN of two or more is its own
# self-contained token, not a sentence's closing full stop — it must still
# get a leading space like any other word ("...day; and" + "..." needs to
# read "...day; and ...", not glue into "and...").
_ELLIPSIS_RE = re.compile(r"^\.{2,}")


def _emit(parts, text):
    """Append `text` to `parts`, inserting one space first if the previous
    fragment and this one would otherwise collide — e.g. a source-literal
    "(b)" sitting in its own <Para> sibling with no tail whitespace glued
    onto the previous sibling's "...omitted;" ("omitted;(b)" instead of
    "omitted; (b)"), a comma immediately followed by the next word with no
    space ("requirement,provided"), or a <BlockAmendment> landing directly
    against a preceding em-dash with nothing between them. Never inserts a
    space directly BEFORE closing/sentence punctuation (see
    _ATTACHES_TO_PRECEDING) — that always glues to what precedes it.

    This is the ONE place that decides fragment spacing — every branch
    below calls it instead of hand-building "f' {x} '"-style padding, so a
    boundary is never glued and never double-spaced (text_of/
    lead_and_trailing_text collapse whitespace runs at the end anyway, so a
    redundant space here is absorbed, never doubled).
    """
    if not text:
        return
    # A redundant adjacent semicolon — real: <BlockAmendment>...ends in a
    # quoted clause's own closing ";"</BlockAmendment><AppendText>;</
    # AppendText> (or "; and"/"; or"), both genuinely present in source
    # with zero separating tail text. Neither side is OUR inserted
    # separator here (that hazard is handled by _with_separator below), so
    # this is real content on both sides — but ";" carries no information
    # doubled (invariant 6 already treats it as an untrackable boundary on
    # both sides for exactly this reason), and printing it twice in a row
    # is never the intended reading. Drop the redundant leading one rather
    # than glue two into "administration; or;;".
    if parts and parts[-1] and parts[-1][-1] == ";" and text[0] == ";":
        text = text[1:]
        if not text:
            return
    attaches_to_preceding = text[0] in _ATTACHES_TO_PRECEDING and not _ELLIPSIS_RE.match(text)
    if (
        parts
        and parts[-1]
        and not parts[-1][-1].isspace()
        and parts[-1][-1] not in _ATTACHES_TO_FOLLOWING
        and not text[0].isspace()
        and not attaches_to_preceding
    ):
        parts.append(" ")
    parts.append(text)


def _with_separator(rendered: str, separator: str, already_terminated_re=_ALREADY_TERMINATED_RE) -> str:
    """`rendered` + `separator`, unless `rendered` is already terminated
    (see _ALREADY_TERMINATED_RE) — appending on top of that would double
    the punctuation rather than just add spacing."""
    if not rendered or already_terminated_re.search(rendered):
        return rendered
    return rendered + separator


# A word-level substitution that is enacted but not yet in force: CLML keeps the
# words that still apply (<Repeal RetainText="true" SubstitutionRef="X">) and gives
# the replacement (<Addition ChangeId="X">) beside them. Text is rendered in one of
# two views: "now" (the retained words, the replacement dropped: the wording in
# force) and "after" (the replacement, the retained words dropped: the wording once
# every pending pair commences). No marker is ever written into the text.
_view = "now"


@contextmanager
def pending_view(view):
    """Render every text in this block in the given view ("now" or "after")."""
    global _view
    before, _view = _view, view
    try:
        yield
    finally:
        _view = before


_TRAILING_NUMBER_RE = re.compile(r"^(.*?)(\d+)$")


def repeal_refs(repeal) -> tuple:
    """The ChangeIds the replacement of a retained repeal may carry: its SubstitutionRef and, because the
    source sometimes points that at a wrapping Addition instead (FPO art 61(1) "supplier"), the repeal's own
    ChangeId counted up by one, which is how CLML numbers a change and the one that replaces it."""
    refs = [repeal.get("SubstitutionRef")]
    found = _TRAILING_NUMBER_RE.match(repeal.get("ChangeId") or "")
    if found:
        refs.append(f"{found.group(1)}{int(found.group(2)) + 1}")
    return tuple(dict.fromkeys(refs))


def _retained_repeals(element):
    return [
        r for r in element.iter(f"{NS}Repeal") if r.get("RetainText") == "true" and r.get("SubstitutionRef")
    ]


def _retained_refs(element):
    """Every ChangeId at or below `element` that a retained repeal's replacement may carry."""
    return [ref for r in _retained_repeals(element) for ref in repeal_refs(r)]


def _holds_replacement(element, ref) -> bool:
    """`element` holds the <Addition>/<Substitution> whose ChangeId is `ref`, and not the retained repeal
    itself: where one Addition wraps both the old words and the new, it carries the same ChangeId and is no
    replacement of its own words."""
    return ref not in _retained_refs(element) and any(
        e.get("ChangeId") == ref
        for tag in ("Addition", "Substitution")
        for e in element.iter(f"{NS}{tag}")
    )


NESTED_MARK = "nested-pending"  # set on a tree element by mark_nested_replacements; never in the source


def mark_nested_replacements(root) -> None:
    """Mark the children of a text element that hold retained-repeal words whose replacement is whole new
    sub-provisions of the same paragraph (ukpga/2002/29 s 362B(7)(a): "the United Kingdom or another EEA State,"
    gives way to items (i) and (ii)). Those items are units of their own (insertion_pending); the words retained
    here are all the paragraph's own text loses, so the pending view leaves the marked child out. A retained
    repeal paired with a later sibling is the ordinary case and is not marked.

    SIDE EFFECT: the mark is an attribute set on the tree element (the pending view reads it where it has no
    parent pointer); `build_commentary_index` calls this, so building the index marks `root`. The attribute is
    never serialised, and the gate parses its own tree and does not read it."""
    for owner in root.iter():
        subs = [c for c in owner if c.tag in _PROVISION_TAGS and c.get("id")]
        if not subs:
            continue
        for text in owner:
            if text in subs or text.tag.split("}")[-1] in ("Pnumber", "Number", "OrderedList", "UnorderedList"):
                continue
            kids = list(text)
            for at, kid in enumerate(kids):
                repeals = _retained_repeals(kid)
                answered = [
                    r for r in repeals
                    if not any(_holds_replacement(later, ref) for ref in repeal_refs(r) for later in kids[at + 1:])
                    and any(_holds_replacement(sub, ref) for ref in repeal_refs(r) for sub in subs)
                ]
                # only when every retained repeal in the child is answered: one with no replacement stays unmarked
                # (its words stay in the pending view) and the gate then reports it
                if repeals and len(answered) == len(repeals):
                    kid.set(NESTED_MARK, "1")


def inline_pending_pairs(element) -> tuple[set, set]:
    """(ids of the children holding a retained repeal, ids of the children holding its
    replacement) for each direct child of `element` whose retained repeal
    (<Repeal RetainText="true" SubstitutionRef="X">, possibly inside another amendment
    wrapper) is followed, as a sibling, by a child holding the <Addition> or
    <Substitution> whose ChangeId is X."""
    # a nested provision, or an item of a definition list, is a unit of its own: a pair spanning
    # two of them is a twin pair (repeal_pending / insertion_pending), not a word-level one
    if getattr(element, "tag", None) == f"{NS}UnorderedList" and element.get("Class") == "Definition":
        return set(), set()
    # (a list child is not paired either: its items are served as sub-points, not in this text)
    skip = {"Pnumber", "Number", "OrderedList", "UnorderedList"}
    children = [  # `element` may be a plain list of children
        c for c in element if c.tag not in _PROVISION_TAGS and c.tag.split("}")[-1] not in skip
    ]
    spans, replacements = {id(c) for c in children if c.get(NESTED_MARK)}, set()
    for index, child in enumerate(children):
        for repeal in _retained_repeals(child):
            for ref in repeal_refs(repeal):  # the SubstitutionRef first, the counted-up ChangeId only as a fallback
                found = next((later for later in children[index + 1:] if _holds_replacement(later, ref)), None)
                if found is not None:
                    spans.add(id(child))
                    replacements.add(id(found))
                    break
    return spans, replacements


def dropped_children(element) -> set:
    """Ids of the children of `element` the current view leaves out."""
    spans, replacements = inline_pending_pairs(element)
    return replacements if _view == "now" else spans - replacements


def _rstrip_parts(parts):
    """Take the trailing whitespace off the end of the fragments so far, across fragments."""
    while parts and not parts[-1].strip():
        parts.pop()
    if parts:
        parts[-1] = parts[-1].rstrip()


_SPACED_DOTS_RE = re.compile(r"^\.\s+\.")


def _drop_gap(parts, child, active=True) -> str:
    """The tail of a child, in an element that holds a pending substitution. A dropped child leaves
    "(7) " + <dropped> + " , the", and the source itself prints " ." and " ," after the words a pair
    replaces: when the tail starts with punctuation that attaches to what precedes it, the space
    before it goes (in both views, so the two wordings read alike). Dot fill (". . .") is left as is."""
    tail = child.tail or ""
    bare = tail.lstrip()
    if active and parts and bare[:1] in _ATTACHES_TO_PRECEDING and not _SPACED_DOTS_RE.match(bare) \
            and not _ELLIPSIS_RE.match(bare):
        _rstrip_parts(parts)
        tail = bare
    return tail


def _emit_child(parts, rendered, active):
    """_emit for a rendered child of an element holding a pending pair: punctuation that opens it
    (", Part 9C" replacing "Part 9C") attaches to the word before, whatever space the source left."""
    bare = rendered.lstrip()
    if active and parts and bare[:1] in _ATTACHES_TO_PRECEDING and not _SPACED_DOTS_RE.match(bare) \
            and not _ELLIPSIS_RE.match(bare):
        _rstrip_parts(parts)
        rendered = bare
    _emit(parts, rendered)


def _render_text(element) -> str:
    """Render an element's text, treating every child as its own fragment
    and letting `_emit` decide the spacing between fragments — rather than
    each branch baking in ad-hoc leading/trailing literals, which is what
    let a table cell's or list item's own separator double up against a
    source that already ended the same way, and let plain sibling elements
    (e.g. two <Para>s in a row) glue together with no rule governing the
    boundary between them at all.

    Plain itertext() flattens every text node with no regard for element
    boundaries. That is fine for prose, but real documents break it in
    several ways: a <BlockAmendment>/<AppendText> can wrap a FULL QUOTED
    provision structure whose own <Pnumber> needs turning into a "(n) "
    marker; a provision, list item, table cell, or plain sibling element
    can sit directly against a preceding/following word with NO whitespace
    at all in the raw XML; and a list item or lettered limb whose OWN
    printed text already ends in ";" (or "; or"/"; and") must not have our
    added separator doubled on top of it.
    """
    parts = []
    if element.text:
        _emit(parts, element.text)
    dropped = dropped_children(element)
    active = any(inline_pending_pairs(element))
    for child in element:
        local = child.tag.split("}")[-1]
        if id(child) in dropped:
            _emit(parts, _drop_gap(parts, child, active))
            continue
        if local == "Pnumber":
            pass  # rendered as this provision's "(n)" marker by the caller, not inline
        elif local in _PROVISION_LOCALNAMES:
            number = number_of(child)
            marker = f"({number}) " if number else ""
            _emit(parts, marker + _render_text(child))
        elif local in _TABLE_CELL_LOCALNAMES:
            _emit(parts, _with_separator(_render_text(child), " |"))
        elif local in _LIST_ITEM_LOCALNAMES:
            rendered = _render_text(child)
            _emit(parts, _with_separator(rendered, ";", _LIST_ITEM_ALREADY_TERMINATED_RE))
        else:  # _WRAPPER_LOCALNAMES and every other tag, including <Para>
            _emit_child(parts, _render_text(child), active)
        if child.tail:
            _emit(parts, _drop_gap(parts, child, active))
    return "".join(parts)


def plain_text(element) -> str:
    """An element's text with word boundaries kept between sibling elements and
    no amendment provenance (prelims and explanatory notes, which carry none)."""
    return _clean(_render_text(element))


def text_of(element, commentaries) -> tuple[str, list[Amendment]]:
    """Full text of an element including nested children, wrappers stripped."""
    found: dict[tuple[str, str], Amendment] = {}
    _collect_amendments(element, commentaries, found)
    return _clean(_render_text(element)), list(found.values())


def lead_and_trailing_text(element, commentaries, is_nested=None) -> tuple[str, str, list[Amendment]]:
    """Split an element's own text around its nested provisions.

    A paragraph commonly reads: lead-in sentence, then lettered points, then
    a closing sentence that applies to all of them. Gluing that closing
    sentence onto the lead corrupts reading order — the same bug already
    found and fixed on the EU side (see Paragraph.trailing_text).

    Every direct child that is NOT itself a provision (P1..P5) contributes
    its text to the lead/trailing split — not just <Text>. A P4para can read
    [Text, BlockAmendment, AppendText]: the substituted wording inside
    BlockAmendment/AppendText is operative law of this instrument (it says
    what the amendment does) and was previously dropped by only collecting
    <Text> children.

    `is_nested`, if given, is a predicate for further child elements that the
    caller emits as units of their own (the definition list of reg 3(1)): like a
    nested provision they are skipped here and mark the start of the trailing text.

    Returns (lead, trailing, amendments). Text inside nested provisions
    belongs to those provisions, not to this split.
    """
    lead_parts, trailing_parts = [], []
    seen_child = False
    found: dict[tuple[str, str], Amendment] = {}

    dropped = dropped_children(element)
    active = any(inline_pending_pairs(element))
    for child in element:
        if child.tag in _PROVISION_TAGS or (is_nested is not None and is_nested(child)):
            seen_child = True
            continue
        _collect_amendments(child, commentaries, found)
        target = trailing_parts if seen_child else lead_parts
        if id(child) not in dropped:
            _emit_child(target, _render_text(child), active)
        tail = _drop_gap(target, child, active)
        if tail:
            _emit(target, tail)

    return _clean("".join(lead_parts)), _clean("".join(trailing_parts)), list(found.values())


def number_of(element) -> str:
    """The printed number of a provision, e.g. "7", "23A", "a", "iii".

    Uses itertext() rather than .text because CLML frequently wraps the
    number itself in amendment markup — <Pnumber><Addition>3</Addition>
    </Pnumber> — where .text is empty. Reading .text here silently drops
    every amendment-inserted provision.
    """
    pnumber = element.find(f"{NS}Pnumber")
    if pnumber is None:
        return ""
    printed = _clean("".join(pnumber.itertext()))
    if not printed:
        # A source defect (GDPR Article 13(5)(a)): the number sits in PuncBefore="(a" with no text.
        opener = (pnumber.get("PuncBefore") or "").lstrip("(")
        if opener.isalnum():
            return opener
    return printed
