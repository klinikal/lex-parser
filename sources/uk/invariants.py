"""Mechanical completeness checks for a parsed UK document.

CLML states its own provision count in the root NumberOfProvisions
attribute and gives every provision a stable id, which together let us
*prove* a parse lost nothing rather than sampling it. That is why the UK
side has no section-by-section second reading like the EU one.

BUT structural completeness (right counts, right ids) is not the same as
textual completeness. Ten real content bugs surfaced while building this
parser and every one of them was invisible to a count — the object graph
was correct while the text underneath it was wrong or missing (a quoted
provision's number glued onto its body text; a whole schedule's content
sitting in a <P> nothing looked at). Invariants 6 and 7 below exist because
of that, and matter more than 1-5.

WHAT THIS DOES AND DOES NOT PROVE — read this before trusting a clean run.

Structural (1, 2, 4, 5): exact and complete within their own scope. 1 and
2 both have one confirmed real blind spot each, documented at their call
sites: 1 can't see a provision id collision hiding inside the same total
count, and 2's set-based id check can't see one of two source elements
sharing an id being dropped when its twin survives (uksi/2011/99,
confirmed real — see _id_map).

Textual (6a/6b together, 7): two directions, each incomplete alone, and
even together they do NOT prove "identical to source" — only "no invented
words" (6a) and "no dropped run of words" (6b) for a node's OWN text
(the subtree scope each function's docstring defines), plus "no wholly
silent unit" (7). Concretely, this harness CANNOT catch:

  - A word-for-word SUBSTITUTION where every substitute word ALSO happens
    to exist elsewhere in the same subtree: 6a only checks that output
    words exist somewhere in source (it would find the substitute words
    too, just not where they really came from), and 6b only checks that
    source words appear somewhere in output (the swapped-out real words
    would then look "covered" by an unrelated occurrence elsewhere). A
    genuinely invented word not present anywhere in the subtree is still
    caught by 6a; a genuinely dropped word not duplicated anywhere else in
    the subtree is still caught by 6b. Only the specific case of a same-
    subtree word swap can slip both checks at once.
  - Any corruption landing entirely on a ';'/'|' boundary — deliberately
    untracked on both sides (see _WORD_RE): there is no character-level
    way to tell an inserted list/table separator from a genuine one
    already in the prose.
  - AnnexPart-level trailing_text with no id-bearing source element behind
    it (a bare stray <P> with no id) — invariant 7 proves such content
    isn't wholly silent, but 6a/6b have nothing to compare its wording
    against.
  - Corruption inside a node whose id collides with another source
    element's (see _id_map): the "any candidate" tolerance is proven safe
    against an unrelated decoy (see the duplicate-id test), but two
    colliding elements with SIMILAR content could in principle mask a
    small defect against each other. Not observed in any cached document;
    flagged here as a residual, not a fixed limit.

Every one of the above is a genuine, currently-undetectable gap, not a
hedge — do not read a clean check_uk_document() run as "byte-identical to
source", only as "no invention, no dropped run, and no wholly silent
unit, that this specific set of checks knows how to look for".

Returns a list of human-readable problems rather than raising, so a caller
can report every failure at once instead of one per run.
"""

import copy
import re
from collections import Counter
from contextlib import contextmanager

from common.invariants import _clean
from common.narrative import sequence
from sources.uk.amendments import build_commentary_index
from sources.uk.clml import (  # _para_children is the parser's own container splice, reused so both read a provision the same way
    UNRESOLVED_CHARACTER_ATTR,
    is_definition_list,
    _child_provisions,
    _para_children,
    _para_container_tag,
    _schedule_number,
    _stray_prose,
    _text,
    dup_id,
    provision_wrappers,
    source_id_of,
    source_ids,
)
from sources.uk.definitions import definition_body, is_placeholder_label, is_real_definition

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"

# Elements whose id we expect to find in the output. Deliberately excludes
# commentary ids (c...), term ids (term-...) and change ids (key-...):
# those are annotations, not provisions.
_PROVISION_TAGS = {f"{NS}P1", f"{NS}P2", f"{NS}P3", f"{NS}P4", f"{NS}P5"}



# sources.uk.amendments._render_text deliberately inserts two separator
# characters that are NOT present in the source: "|" after table cells and
# ";" after list items — real content sometimes already ends the same way
# (a genuine trailing semicolon in ordinary prose, "...such applications;"),
# and there is no character-level way to tell the two apart (both render
# identically). So this treats ';' and '|' as WORD BOUNDARIES on both the
# source and the output side of the comparison — never deleted, just never
# required to line up either. That is symmetric (it can't manufacture a
# false match, since both sides lose the same information) and resolves the
# ambiguity the corresponding character-strip approach could not (see the
# task report for the false-positive run that using a strip-not-boundary
# approach produced on real documents).
_WORD_RE = re.compile(r"[^\s;|]+")

def _unit_words(*texts) -> list[str]:
    return _WORD_RE.findall(" ".join(texts))

_PROVISION_LOCALNAMES = {"P1", "P2", "P3", "P4", "P5"}

# A provision's own <Pnumber> is a sibling of its PNpara, not part of its
# text — the parser never includes it in text/trailing_text (its value goes
# to the `number`/`key` field instead), so the reference render must not
# render it either, or its digit/letter glues onto whatever text happens to
# follow it with no natural separator (real: a P2's own Pnumber "2"
# followed immediately by its P2para's "In these Regulations—", which the
# parser correctly keeps as separate "number" and "text" but a naive
# render would show as source token "2In").
_SKIP_LOCALNAMES = {"Pnumber"}
_PARA_LOCALNAME_RE = re.compile(r"P[1-5]para$")

# sources.uk.amendments._render_text always inserts a dedicated separator
# character after a table cell (" |") — never present in source. _WORD_RE
# treats it as a boundary, so the reference render only needs to force a
# plain word-boundary SPACE at this tag, not reproduce the exact
# punctuation, for the two sides to tokenize the same way. Without this, a
# source that itself ends a cell with adjacent punctuation and nothing
# else — real: a table cell's own text ending "...2012." immediately
# followed by a sibling <AppendText>.</AppendText> with no separating
# tail — renders as ONE glued reference token ("2012..") against an output
# that the inserted "|" splits into two ("2012." + "."), which fails the
# subsequence check despite carrying identical words.
_SEPARATED_LOCALNAMES = {"td", "th"}

# A <ListItem> gets the same treatment, EXCEPT the real renderer only
# inserts its ";" separator when the item's own text isn't already
# terminated (see sources.uk.amendments._LIST_ITEM_ALREADY_TERMINATED_RE)
# — real: "...Regulations 2017." followed by a sibling
# <AppendText>.</AppendText>, where forcing a boundary space here would
# make the reference expect "2017. ." while the real renderer (correctly
# not doubling the "." with a synthetic ";") produces "2017..". This must
# mirror that condition exactly, or a genuinely already-terminated item
# reads as node-gluing corruption that isn't there.
_LIST_ITEM_LOCALNAMES = {"ListItem"}
_LIST_ITEM_ALREADY_TERMINATED_RE = re.compile(r"[.,;:]\s*$|;\s*(or|and)\s*$", re.IGNORECASE)

# The following four sets/regex, and _emit_ref, are an independent
# reimplementation of sources.uk.amendments._emit's fragment-boundary rule —
# NOT imported, to keep common/ independent of sources/uk/ (the reverse
# dependency direction the rest of this codebase uses), but must stay
# behaviourally IDENTICAL to it: this reference render exists specifically
# so a regression in the real renderer's spacing logic still produces a
# source reference that requires the separator it dropped. See
# sources/uk/amendments.py's own comments for the real documents each one
# was found against; duplicated here only where the reasoning differs.
_ATTACHES_TO_PRECEDING = set(").,;:!?”’\"'—")
_ATTACHES_TO_FOLLOWING = set("(“‘\"'")
_ELLIPSIS_RE = re.compile(r"^\.{2,}")


def _emit_ref(parts, text):
    """See sources.uk.amendments._emit — identical rule, reimplemented."""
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


# A word-level substitution not yet in force (<Repeal RetainText="true" SubstitutionRef="X"> and, beside it,
# the <Addition ChangeId="X">). `text` is the wording in force (the Additions of such pairs left out);
# `pending_text` is the wording once they commence (the retained Repeals left out). The reference render
# below leaves out whichever the current view does not read. An independent reimplementation of
# sources.uk.amendments.dropped_children, as everything here is of the parser's own helpers.
_REF_VIEW = "now"


@contextmanager
def _ref_view(view):
    global _REF_VIEW
    before, _REF_VIEW = _REF_VIEW, view
    try:
        yield
    finally:
        _REF_VIEW = before


def _repeal_refs(repeal) -> tuple:
    """The ChangeIds the replacement of a retained repeal may carry: its SubstitutionRef or, where the source
    points that at a wrapping Addition (FPO art 61(1)), its own ChangeId counted up by one."""
    found = re.match(r"^(.*?)(\d+)$", repeal.get("ChangeId") or "")
    return tuple(dict.fromkeys([repeal.get("SubstitutionRef")] + ([f"{found.group(1)}{int(found.group(2)) + 1}"] if found else [])))


def _holds_new_wording(element, ref) -> bool:
    """`element` holds the <Addition ChangeId=ref> that replaces the retained repeal of `ref`, and not that
    repeal itself (one Addition may wrap both the old words and the new, carrying the same ChangeId)."""
    if any(
        r.get("RetainText") == "true" and ref in _repeal_refs(r) for r in element.iter(f"{NS}Repeal")
        if r.get("SubstitutionRef")
    ):
        return False
    return any(
        e.get("ChangeId") == ref and e.tag in (f"{NS}Addition", f"{NS}Substitution") for e in element.iter()
    )


def _pending_dropped(element) -> set:
    """Ids of the children of `element` the current view leaves out of its text."""
    spans, replacements = _pending_sets(element)
    return replacements if _REF_VIEW == "now" else spans - replacements


_NESTED_KIDS: set = set()  # ids of children whose retained words the output's own sub-points replace
_NESTED_ANSWERED: set = set()  # ids of the retained repeals those sub-points answer


def _find_nested_replacements(root, data):
    """Children of a text element holding retained-repeal words whose replacement is whole new sub-provisions of the
    same paragraph (ukpga/2002/29 s 362B(7)(a)). Judged from the OUTPUT, not by the parser's rule: the paragraph must be
    served `amended_pending` with a `pending_text` and one of those sub-provisions served `insertion_pending`; and a
    child counts only if EVERY retained repeal in it is answered by a sub-provision's <Addition>, so an unrelated
    retained repeal beside it stays unpaired and fails the check that follows."""
    _NESTED_KIDS.clear()
    _NESTED_ANSWERED.clear()
    served = {u["id"]: u for u in _iter_units(data) if u.get("id")}
    for provision in root.iter():
        if provision.tag.split("}")[-1] not in _PROVISION_LOCALNAMES or not provision.get("id"):
            continue
        unit = served.get(provision.get("id"))
        if not unit or unit.get("status") != "amended_pending" or not unit.get("pending_text"):
            continue
        for owner in provision:
            subs = [c for c in owner if c.tag.split("}")[-1] in _PROVISION_LOCALNAMES and c.get("id")]
            if not subs or not any((served.get(c.get("id")) or {}).get("status") == "insertion_pending" for c in subs):
                continue
            for text in owner:
                if text in subs or text.tag.split("}")[-1] in ("Pnumber", "Number", "OrderedList", "UnorderedList"):
                    continue
                kids = list(text)
                for at, kid in enumerate(kids):
                    repeals = [r for r in kid.iter(f"{NS}Repeal") if r.get("RetainText") == "true" and r.get("SubstitutionRef")]
                    answered = [
                        r for r in repeals
                        if not any(_holds_new_wording(later, ref) for ref in _repeal_refs(r) for later in kids[at + 1:])
                        and any(_holds_new_wording(sub, ref) for ref in _repeal_refs(r) for sub in subs)
                    ]
                    if repeals and len(answered) == len(repeals):
                        _NESTED_KIDS.add(id(kid))
                        _NESTED_ANSWERED.update(id(r) for r in answered)


def _pending_sets(element):
    """(children holding a retained repeal, children holding its replacement) of `element`."""
    if element.tag == f"{NS}UnorderedList" and element.get("Class") == "Definition":
        return set(), set()
    if element.tag.split("}")[-1] in _PROVISION_LOCALNAMES:
        return set(), set()  # a pair between a provision's own paragraphs is a twin, not a pair of words
    kids = [
        k for k in element
        if k.tag.split("}")[-1] not in _PROVISION_LOCALNAMES | {"Pnumber", "Number", "OrderedList", "UnorderedList"}
    ]
    spans, replacements = {id(k) for k in kids if id(k) in _NESTED_KIDS}, set()
    for at, kid in enumerate(kids):
        for repeal in kid.iter(f"{NS}Repeal"):
            if repeal.get("RetainText") != "true" or not repeal.get("SubstitutionRef"):
                continue
            for ref in _repeal_refs(repeal):
                found = next((later for later in kids[at + 1:] if _holds_new_wording(later, ref)), None)
                if found is not None:
                    spans.add(id(kid))
                    replacements.add(id(found))
                    break
    return spans, replacements


def _rstrip_parts(parts):
    """Take the trailing whitespace off the end of the fragments so far, across fragments."""
    while parts and not parts[-1].strip():
        parts.pop()
    if parts:
        parts[-1] = parts[-1].rstrip()


def _drop_gap_ref(parts, child, active=True) -> str:
    """See sources.uk.amendments._drop_gap: the tail of a child of an element with a pending pair, with no
    space before punctuation that attaches to what precedes it."""
    tail = child.tail or ""
    bare = tail.lstrip()
    if active and parts and bare[:1] in _ATTACHES_TO_PRECEDING and not re.match(r"^\.\s+\.", bare) \
            and not _ELLIPSIS_RE.match(bare):
        _rstrip_parts(parts)
        tail = bare
    return tail


def _emit_child_ref(parts, rendered, active):
    """See sources.uk.amendments._emit_child."""
    bare = rendered.lstrip()
    if active and parts and bare[:1] in _ATTACHES_TO_PRECEDING and not re.match(r"^\.\s+\.", bare) \
            and not _ELLIPSIS_RE.match(bare):
        _rstrip_parts(parts)
        rendered = bare
    _emit_ref(parts, rendered)


def _reference_render(element) -> str:
    """Reconstruct the text `element`'s subtree SHOULD render to, applying
    the same fragment-boundary spacing rule the real renderer uses (see
    _emit_ref) to every child uniformly, skipping a provision's own
    Pnumber entirely (see _SKIP_LOCALNAMES). This is the ground truth
    invariant 6 checks the actual parsed text against.

    An id-BEARING nested provision always gets a forced boundary space on
    both sides — real output never actually concatenates its text into a
    sibling's (it always becomes a separate Paragraph/Point via
    lead_and_trailing_text/_child_provisions, which excludes it from this
    element's own text entirely), so a hard boundary is always a safe
    assumption for it, unlike every other child here, which only gets
    `_emit_ref`'s generic collision check. This function alone walks the
    FULL source subtree regardless of id (it is the superset check), so it
    is the one place that must assume this on its own — real: a repealed
    placeholder body ". . . . ." (space-separated dots, not the tight
    "..." _ELLIPSIS_RE already handles) as an id-bearing nested P3,
    immediately after a lead sentence ending "and—", would otherwise glue
    into one token ("and—.") the real, structurally separate output never
    produces.

    An id-LESS nested provision (quoted, inside a BlockAmendment) is
    treated exactly like the real renderer treats it: its own "(n) "
    marker prepended, then generic collision detection only, no forced
    boundary — because that IS how the real renderer's own provision
    branch treats it (sources.uk.amendments._render_text never sees an
    id-bearing provision inside a generic recursive walk; only a quoted
    one, exactly the shape a BlockAmendment wraps).
    """
    parts = []
    if element.text:
        _emit_ref(parts, element.text)
    dropped = _pending_dropped(element)
    active = any(_pending_sets(element))
    for child in element:
        local = child.tag.split("}")[-1]
        if id(child) in dropped:
            _emit_ref(parts, _drop_gap_ref(parts, child, active))
            continue
        if local in _SKIP_LOCALNAMES:
            pass
        elif local in _PROVISION_LOCALNAMES and child.get("id"):
            _emit_ref(parts, " ")
            _emit_ref(parts, _reference_render(child))
            _emit_ref(parts, " ")
        elif local in _PROVISION_LOCALNAMES:
            marker = _quoted_marker(child)
            _emit_ref(parts, marker + _reference_render(child))
        elif local in _SEPARATED_LOCALNAMES:
            _emit_ref(parts, _reference_render(child))
            _emit_ref(parts, " ")
        elif local in _LIST_ITEM_LOCALNAMES:
            rendered_child = _reference_render(child)
            _emit_ref(parts, rendered_child)
            if not _LIST_ITEM_ALREADY_TERMINATED_RE.search(rendered_child):
                _emit_ref(parts, " ")
        else:
            _emit_child_ref(parts, _reference_render(child), active)
        if child.tail:
            _emit_ref(parts, _drop_gap_ref(parts, child, active))
    return "".join(parts)


def _quoted_marker(element) -> str:
    """The literal "(n) " marker text sources.uk.amendments._render_text
    inserts for THIS element when it is a quoted (id-less) provision, or
    "" if it has no printed number. Reimplemented locally rather than
    imported from sources.uk.amendments to keep common/ independent of
    sources/uk/ (the reverse dependency direction the rest of this codebase
    uses) — the extraction itself is one line.
    """
    pnumber = element.find(f"{NS}Pnumber")
    if pnumber is None:
        return ""
    number = _clean("".join(pnumber.itertext()))
    return f"({number}) " if number else ""


def _expected_markers(element) -> set[str]:
    """Every "(n)" marker token that legitimately appears in `element`'s
    OWN rendered text — one per id-less (quoted, BlockAmendment) nested
    provision anywhere in its subtree. Used to scope invariant 6's
    tolerance for marker tokens to markers this specific node's source
    actually justifies, rather than stripping any "(word)"-shaped token
    from anywhere in the output unconditionally (see the task report's
    C2 fix: an unscoped strip could empty out — and so silently wave
    through — a node whose real content was replaced by marker-shaped
    text with nothing structural backing it).
    """
    markers = set()
    for descendant in element.iter():
        local = descendant.tag.split("}")[-1]
        if local in _PROVISION_LOCALNAMES and not descendant.get("id"):
            marker = _quoted_marker(descendant).strip()
            if marker:
                markers.add(marker)
    return markers


def _own_reference_render(element, owned=True) -> str:
    """Reference text for what `element`'s OWN output (text +
    trailing_text) should account for — the coverage half of invariant 6.

    Differs from _reference_render (which builds a SUPERSET the output is
    checked against for invented content) in two ways, both needed because
    coverage needs the two sides to line up closely, not just tolerate a
    one-directional superset:

    - A nested provision that carries its own `id` has its CONTENT excluded
      (but still leaves a boundary space, exactly like _reference_render's
      treatment of it) — that content is a separate Paragraph/Point in the
      output, accounted for by ITS OWN coverage check. If it stayed in this
      element's own scope, this node's coverage check would demand content
      the parser correctly put somewhere else. The boundary space still
      matters: real output legitimately has a lead sentence ending right
      before such a child and a trailing sentence starting right after it
      (e.g. "...having—" / points (a)-(c) / "in the United Kingdom."), and
      without a forced boundary here those two would glue into one word
      exactly the way excluding the child's tag ALSO excludes the natural
      separation between what surrounds it.
    - A nested provision with NO id (quoted, inside a BlockAmendment) is
      rendered WITH its literal "(n) " marker text, not just a boundary
      space — that marker is exactly what real output contains for it, so
      generating it here means the coverage comparison needs no separate
      marker-tolerance step at all (contrast _reference_render, which
      can't do this because it has no way to know in which direction a
      real regression might drop the marker).

    `owned` is True for a provision the parser emitted as a unit (the top-level
    call) and for its own <PNpara>, and only there: the items of a definition
    list sitting directly in such a paragraph are emitted as Points of their own
    (sources.uk.clml._child_points) and so, like a nested provision, are not
    this node's own text. A definition list quoted inside a BlockAmendment is not
    split by the parser and stays in the text.
    """
    parts = []
    if element.text:
        _emit_ref(parts, element.text)
    here = element.tag.split("}")[-1]
    in_own_para = owned and bool(_PARA_LOCALNAME_RE.match(here))
    dropped = _pending_dropped(element)
    active = any(_pending_sets(element))
    for child in element:
        local = child.tag.split("}")[-1]
        if id(child) in dropped:
            _emit_ref(parts, _drop_gap_ref(parts, child, active))
            continue
        child_owned = owned and here in _PROVISION_LOCALNAMES and bool(_PARA_LOCALNAME_RE.match(local))
        if local in _SKIP_LOCALNAMES:
            pass
        elif local in _PROVISION_LOCALNAMES and child.get("id"):
            _emit_ref(parts, " ")  # content excluded, but the boundary is real
        elif in_own_para and is_definition_list(child):
            _emit_ref(parts, " ")  # its items are Points of their own: see _invariant_definition_lists
        elif local in _PROVISION_LOCALNAMES:
            marker = _quoted_marker(child)
            _emit_ref(parts, marker + _own_reference_render(child, False))
        elif local in _SEPARATED_LOCALNAMES:
            _emit_ref(parts, _own_reference_render(child, False))
            _emit_ref(parts, " ")
        else:
            _emit_child_ref(parts, _own_reference_render(child, child_owned), active)
        if child.tail:
            _emit_ref(parts, _drop_gap_ref(parts, child, active))
    return "".join(parts)




def _count_provisions(data):
    """Top-level provisions plus schedule paragraphs — the P1-with-id
    equivalents (see check_uk_document invariant 1 for why this is not
    raw NumberOfProvisions). Every schedule item counts, whatever its id:
    an item with no source element must not slip past the count."""
    count = len(data.get("articles", []))
    for annex in data.get("annexes", []):
        for part in annex.get("parts", []):
            count += len(part.get("items", []))
    return count


def _count_schedule_wrappers(root):
    """Bare <P> wrappers of P2..P5 provisions in this instrument's own
    schedules. The parser emits each as one schedule item (see
    sources.uk.clml._schedule_wrapper) although it is not a P1."""
    return sum(
        len(list(provision_wrappers(body)))
        for schedule in root.iter(f"{NS}Schedule")
        if schedule.get("id")
        for body in schedule.findall(f"{NS}ScheduleBody")
    )


def _id_map(root):
    """Every element carrying an id, keyed by that id, as a LIST — ids are
    assumed unique but real published CLML isn't always internally
    consistent (confirmed real: uksi/2011/99 has two distinct <P3>
    elements, in different schedule paragraphs, both id="schedule-5-
    paragraph-2-1B-c" — a genuine source data quirk, not something this
    parser produced or can resolve). Callers matching a single output node
    against "its" source element should treat a match against ANY
    candidate in the list as sufficient, since there is no ordinal
    information here to say which of two colliding ids an output node
    "really" corresponds to.
    """
    found: dict[str, list] = {}
    for element in root.iter():
        eid = element.get("id")
        if eid:
            found.setdefault(eid, []).append(element)
    return found


def _source_words(element):
    """Reference word list for `element`, from _reference_render — see its
    docstring for exactly where a boundary is (and isn't) forced."""
    return _WORD_RE.findall(_reference_render(element))


def _is_subsequence(needles, haystack):
    it = iter(haystack)
    for needle in needles:
        for item in it:
            if item == needle:
                break
        else:
            return False
    return True


def check_uk_document(root, data) -> list[str]:
    """Return every way this parse is provably incomplete. Empty == proved."""
    problems = []
    _find_nested_replacements(root, data)

    # 1. Provision count. NumberOfProvisions on the root counts EVERY P1
    #    element in the document, including ones quoted verbatim inside a
    #    <BlockAmendment> (another instrument's text, being
    #    substituted/inserted/repealed by this one — CLML counts those too).
    #    Every such quoted P1 lacks an id; every real provision of this
    #    instrument has one (see sources.uk.clml module docstring). So the
    #    number to reproduce is P1-elements-with-an-id, not raw
    #    NumberOfProvisions — using the raw count would demand the parser
    #    fabricate ids for text that belongs to a different instrument.
    #    Verified against all three cached documents (262/183/311 vs raw
    #    281/188/330 — the gap is exactly the BlockAmendment-quoted count).
    declared = root.get("NumberOfProvisions")
    if declared is not None:
        own_p1_with_id = sum(
            1 for e in root.iter(f"{NS}P1") if e.get("id")
        )
        own_p1_with_id += _count_schedule_wrappers(root)
        actual = _count_provisions(data)
        if actual != own_p1_with_id:
            problems.append(
                f"provision count: source has {own_p1_with_id} P1 element(s) "
                f"carrying an id (of {declared} total incl. quoted "
                f"BlockAmendment text), output has {actual}"
            )

    # 2. Id completeness. Every provision element carrying an id must appear
    #    in the output exactly once. This is what proves nothing was dropped.
    #    Real sources sometimes give two elements one id (uksi/2011/99 has two
    #    distinct <P3> elements both id="schedule-5-paragraph-2-1B-c"; see
    #    _id_map). Both are real text, so both are emitted (the later ones keyed
    #    "-dup<n>").
    #    Ids are counted, not held as a set, so losing either twin fails.
    source_counts = Counter(
        element.get("id")
        for element in root.iter()
        if element.tag in _PROVISION_TAGS and element.get("id")
    )
    known = _id_map(root)
    emitted = Counter(
        source_id_of(node.get("source_id") or node["id"], known) for node in _iter_units(data)
    )
    missing = {i for i, count in source_counts.items() if emitted[i] < count}
    if missing:
        sample = sorted(missing)[:10]
        problems.append(
            f"{len(missing)} provision id(s) in the source are absent from the "
            f"output, e.g. {sample}"
        )

    # 3. Definition completeness. Every <Term> must yield a glossary entry
    #    — EXCEPT one quoted inside a <BlockAmendment> (defines a term for
    #    another instrument, not this one), sitting in <ExplanatoryNotes>
    #    (explicitly not part of the law), or inside a footnote <Commentary>
    #    (annotates the text, isn't the text) — same discriminator as
    #    sources.uk.definitions._is_own_definition_site; a Term has no id of
    #    its own to gate on, so ancestry is checked instead. Terms repeat
    #    across a document, so compare distinct terms.
    parents = {id(child): parent for parent in root.iter() for child in parent}
    _non_law_tags = {
        f"{NS}{tag}" for tag in ("BlockAmendment", "InlineAmendment", "ExplanatoryNotes", "Commentary")
    }

    def _is_own_term(element):
        node = element
        while id(node) in parents:
            node = parents[id(node)]
            if node.tag in _non_law_tags:
                return False
        return True

    # A Term whose every own occurrence has no real definition text (a name
    # in an amending list, a repealed section's dots) is a mention, not a
    # definition, and is not expected. The same shared test the extractor uses.
    commentaries = build_commentary_index(root)
    #
    # Drafting labels — (“A”), (“X1”), (“CL”) — are excluded from the glossary
    # on purpose (sources.uk.definitions.is_placeholder_label). They are
    # COUNTED here, not silently dropped: a term seen only as a label must be
    # absent from the output glossary (else the exclusion did not happen), and
    # every other Term must be present (else a real definition was lost).
    source_terms = set()
    bodies = {}  # term -> the opening words of each definition body found for it
    label_terms = set()
    no_body = set()
    table_terms = set()
    for t in root.iter(f"{NS}Term"):
        term = " ".join("".join(t.itertext()).split())
        if term and _is_own_term(t):
            body = definition_body(t, parents, commentaries)
            if body is None:
                if _in_table_cell(t, parents):
                    table_terms.add(term)  # a quoted control-list word in a table cell: recorded, not a lost definition
                else:
                    no_body.add(term)
            if body is not None and is_real_definition(body, term):
                if is_placeholder_label(t, parents):
                    label_terms.add(term)
                else:
                    source_terms.add(term)
                    bodies.setdefault(term, []).append(" ".join(body.split())[:40])
    label_terms -= source_terms  # a term that is a label here but a real definition elsewhere stays expected
    output_terms = {d["term"] for d in data.get("definitions", [])}
    leaked_labels = label_terms & output_terms
    if leaked_labels:
        problems.append(
            f"{len(leaked_labels)} drafting label(s) leaked into the glossary, "
            f"e.g. {sorted(leaked_labels)[:10]}"
        )
    if no_body:
        problems.append(
            f"{len(no_body)} <Term> element(s) sit where no definition text can be found, so they are "
            f"not in the glossary, e.g. {sorted(no_body)[:10]} (served as unextracted_definitions)"
        )
    # A <Term> inside a table cell (Russia regulations Schedule 2: the goods-control lists mark the words
    # they quote) has no definition text to take. It is tolerated only if the output records it.
    recorded = {" ".join(str(u.get("term", "")).split()) for u in data.get("unextracted_definitions", [])}
    unrecorded = table_terms - recorded
    if unrecorded:
        problems.append(
            f"{len(unrecorded)} <Term> element(s) in table cells are not recorded in unextracted_definitions, "
            f"e.g. {sorted(unrecorded)[:10]}"
        )
    # Some sources put the quotes inside <Term>; the glossary may then hold the term with or without them.
    # The unquoted entry must be that definition's own: one whose text opens with a body the source gives this term.
    def _answered(term):
        bare = term.strip(_QUOTE_GLYPHS + " ")
        return any(
            d["term"] == bare and any(opening and opening in " ".join(d["text"].split()) for opening in bodies[term])
            for d in data.get("definitions", [])
        )

    missing_terms = {t for t in source_terms - output_terms if not _answered(t)}
    if missing_terms:
        problems.append(
            f"{len(missing_terms)} <Term> element(s) produced no glossary entry, "
            f"e.g. {sorted(missing_terms)[:10]}"
        )

    #    3b. A glossary entry that is empty, punctuation only, or just its own
    #    term ("X means X") is no definition.
    bare = sorted(
        d["citation_id"]
        for d in data.get("definitions", [])
        if not is_real_definition(d["text"], d["term"])
    )
    if bare:
        problems.append(
            f"{len(bare)} glossary entr(ies) have no real definition text "
            f"(empty, punctuation only, or the bare term), e.g. {bare[:10]}"
        )

    #    3c. Every emitted unit carries an id, and no two share one. A
    #    Paragraph that is an Article's only unnumbered paragraph shares its
    #    Article's id by convention and is the one exemption.
    problems.extend(_invariant_ids(data))

    # 4. Amendment resolution. Every CommentaryRef must have resolved; an
    #    empty note means provenance was silently lost.
    def walk_amendments(node):
        if isinstance(node, dict):
            for amendment in node.get("amendments", []) or []:
                if not amendment.get("note"):
                    yield amendment.get("ref")
            for value in node.values():
                yield from walk_amendments(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk_amendments(value)

    unresolved = [ref for ref in walk_amendments(data) if ref is not None]
    if unresolved:
        problems.append(
            f"{len(unresolved)} amendment(s) have an unresolved commentary note, "
            f"e.g. {unresolved[:5]}"
        )

    # 5. Regeneration determinism is checked by the test suite directly
    #    (parsing the same file twice and diffing JSON) — nothing to check
    #    against a single (root, data) pair here.

    # 6. Text integrity, two directions. Neither alone proves completeness
    #    — see each function's docstring — which is why both run.
    #    6a: output invents nothing (no node-gluing corruption).
    problems.extend(_invariant_6_no_invention(root, data))
    #    6b: output omits nothing (no mid-provision truncation).
    problems.extend(_invariant_6_coverage(root, data))
    #    6c: a provision's own text among its subsections is neither invented
    #    nor dropped.
    problems.extend(_invariant_6_provision_text(root, data))

    #    6d: a glossary list emitted as Points says exactly what the source's
    #    list says, in order.
    problems.extend(_invariant_definition_lists(root, data))

    # 7. Nothing silently empty.
    problems.extend(_invariant_7(root, data))

    # 8. Unresolved <Character Name> glyphs. sources.uk.clml substitutes a
    #    plain space for any Name it can't resolve via its explicit map or
    #    unicodedata.lookup(), rather than aborting the parse (see that
    #    module's _NAMED_CHARACTERS docstring) — this is what makes that
    #    substitution visible instead of silent.
    unresolved_names = [
        element.get(UNRESOLVED_CHARACTER_ATTR)
        for element in root.iter(f"{NS}Character")
        if element.get(UNRESOLVED_CHARACTER_ATTR) is not None
    ]
    if unresolved_names:
        problems.append(
            f"{len(unresolved_names)} <Character> element(s) had an unmapped "
            f"Name and were rendered as a plain space, e.g. {unresolved_names[:10]}"
        )

    # 9. Schedule paragraphs come out in source order. Ids and counts cannot
    #    see a reorder: grouped-then-ungrouped emission once passed every
    #    other check.
    problems.extend(_invariant_schedule_order(root, data))

    # 6e. The same three checks on the wording once every pending substitution commences
    #     (`pending_text` read as `text`, the retained words left out of the reference).
    pending_nodes = [n for n in _iter_pending_nodes(data) if n.get("pending_text") and "text" in n]
    if pending_nodes:
        after = copy.deepcopy(data)
        for node in _iter_pending_nodes(after):
            if node.get("pending_text") and "text" in node:
                node["text"] = node["pending_text"]
        with _ref_view("after"):
            for check in (_invariant_6_no_invention, _invariant_6_coverage, _invariant_6_provision_text):
                problems.extend(f"(pending wording) {p}" for p in check(root, after))

    # 10. Labels are citations: none may be malformed, and two units may not answer to one.
    problems.extend(_invariant_uk_labels(data))

    # 11. Every word-level pending substitution in the source is served as `text` (in force now) and
    #     `pending_text` (once it commences), and the unit that holds it says so.
    problems.extend(_invariant_uk_pending(root, data))
    problems.extend(_invariant_uk_pending_items(root, data))

    return problems


def _invariant_uk_pending(root, data) -> list[str]:
    """A <Repeal RetainText="true" SubstitutionRef="X"> followed, beside it, by the <Addition
    ChangeId="X"> is a substitution enacted but not in force. The unit holding it serves `text`
    (the retained words, the replacement left out) and `pending_text` (the replacement, the retained
    words left out) and has status "amended_pending"; a heading serves `title` and `pending_title`.

    Counted from the source independently of the parser: the number of elements holding such pairs
    against the number of units carrying a pending wording, and the words each side gains and loses
    (summed over the document, signed, so the old and new wording of every pair must both be there)."""
    skip = {f"{NS}{tag}" for tag in ("ExplanatoryNotes", "Commentary", "Pnumber", "Number")}
    parents = {id(child): parent for parent in root.iter() for child in parent}

    unserved = {f"{NS}Pblock", f"{NS}PsubBlock", f"{NS}Schedule"}  # their headings are not served: no unit has a title for them

    def in_skipped(element):
        while element is not None:
            if element.tag in skip:
                return True
            if element.tag == f"{NS}Title" and (
                getattr(parents.get(id(element)), "tag", None) in unserved
                or any(getattr(a, "tag", None) == f"{NS}Schedule" for a in _ancestors(element, parents))
            ):
                return True
            element = parents.get(id(element))
        return False

    def unit_key(element):
        """What the output holds for this element: a definition-list item is a Point of its own,
        a heading belongs to its provision, any other text is its nearest provision's."""
        if element.tag == f"{NS}ListItem" and is_definition_list(parents.get(id(element))):
            return ("item", id(element))
        if element.tag == f"{NS}Title":
            return ("title", id(element))
        node = element
        while node is not None and not node.get("id"):
            node = parents.get(id(node))
        return ("id", node.get("id") if node is not None else None)

    def words(element):
        return _pending_words(" ".join(element.itertext()))

    hosts = set()
    paired = set()  # the retained repeals that have their replacement beside them
    delta = {}  # word -> (words the pending wording has) - (words the wording in force has)

    def add(found, sign):
        for word in found:
            delta[word] = delta.get(word, 0) + sign

    for element in root.iter():
        # a nested provision is a unit of its own: a pair spanning two provisions is a twin pair
        kids = [
            k for k in element
            if k.tag.split("}")[-1] not in _PROVISION_LOCALNAMES | {"OrderedList", "UnorderedList"}  # lists: sub-points
        ]
        if element.tag == f"{NS}UnorderedList" and element.get("Class") == "Definition":
            continue  # each item is a unit of its own
        if element.tag.split("}")[-1] in _PROVISION_LOCALNAMES:
            continue  # a pair between a provision's own paragraphs is a twin, not a pair of words
        # the children holding a retained repeal that has its replacement in a later child, and those replacements
        spans, replacements = {id(k): k for k in kids if id(k) in _NESTED_KIDS}, {}
        for at, kid in enumerate(kids):
            for repeal in kid.iter(f"{NS}Repeal"):
                if repeal.get("RetainText") != "true" or not repeal.get("SubstitutionRef") or in_skipped(repeal):
                    continue
                for ref in _repeal_refs(repeal):
                    found = next((later for later in kids[at + 1:] if _holds_new_wording(later, ref)), None)
                    if found is not None:
                        spans[id(kid)], replacements[id(found)] = kid, found
                        paired.add(id(repeal))
                        break
        paired.update(i for i in _NESTED_ANSWERED if any(id(kid) in _NESTED_KIDS for kid in spans.values()))
        if spans:
            hosts.add(unit_key(element))
        for kid in spans.values():
            add(words(kid), -1)
        for kid in replacements.values():
            add(words(kid), +1)

    # Every other retained repeal with a SubstitutionRef must be a whole-provision pair (the unit it sits in is
    # repeal_pending or insertion_pending), not words silently served glued or unserved.
    pending_ids = {n["id"] for n in _iter_pending_nodes(data) if n.get("status") in ("repeal_pending", "insertion_pending")}
    pending_ids |= {n["id"] for n in _iter_text_nodes(data) if n.get("status") in ("repeal_pending", "insertion_pending")}
    loose = []
    for repeal in root.iter(f"{NS}Repeal"):
        if repeal.get("RetainText") != "true" or not repeal.get("SubstitutionRef") or id(repeal) in paired:
            continue
        if any(getattr(a, "tag", None) in (f"{NS}ExplanatoryNotes", f"{NS}Commentary", f"{NS}BlockAmendment")
               for a in _ancestors(repeal, parents)) or in_skipped(repeal):
            continue
        owner = next((a for a in _ancestors(repeal, parents) if a.get("id") and a.tag.split("}")[-1] in _PROVISION_LOCALNAMES), None)
        item = next((a for a in _ancestors(repeal, parents) if a.tag == f"{NS}ListItem"), None)
        if item is not None and owner is not None and _whole_item_retained(item) and any(
            u.startswith(owner.get("id") + "-") for u in pending_ids
        ):
            continue  # a whole list entry repealed but kept: its Point is repeal_pending
        if owner is None or owner.get("id") not in pending_ids:
            loose.append(owner.get("id") if owner is not None else "(no provision)")
    problems, units, seen = [], 0, set()
    if loose:
        problems.append(
            f"{len(loose)} retained repeal(s) with a SubstitutionRef are neither a served pending wording nor a "
            f"whole-provision pair (repeal_pending / insertion_pending), e.g. in {sorted(set(loose))[:8]}"
        )
    for node in _iter_pending_nodes(data):
        if id(node) in seen:
            continue
        seen.add(id(node))
        pending = node.get("pending_text") or node.get("pending_title")
        if bool(pending) != (node.get("status") == "amended_pending") and node.get("status") in ("", "amended_pending"):
            problems.append(f"{node['id']}: status {node.get('status')!r} does not match its pending wording")
        if not pending:
            continue
        units += 1
        for field, later in (("text", "pending_text"), ("title", "pending_title")):
            if node.get(later):
                now = node.get(field, "") + " " + (node.get("trailing_text", "") if field == "text" else "")
                after = node[later] + " " + (node.get("trailing_text", "") if field == "text" else "")
                add(_pending_words(after), -1)  # the source side counted new - old: the two must cancel
                add(_pending_words(now), +1)
    for entry in data.get("definitions", []):
        if bool(entry.get("pending_text")) != (entry.get("status") == "amended_pending"):
            problems.append(f"{entry['citation_id']}: definition status does not match its pending wording")
    if units != len(hosts):
        problems.append(
            f"pending substitutions: source has {len(hosts)} element(s) holding retained-repeal/replacement pairs, "
            f"output has {units} unit(s) with a pending wording"
        )
    off = {w: n for w, n in delta.items() if n}
    if off:
        problems.append(
            f"pending substitutions: the pending wording does not differ from the wording in force by what the "
            f"source's pairs say (word counts off by {dict(list(off.items())[:8])})"
        )
    return problems


def _invariant_uk_pending_items(root, data) -> list[str]:
    """A list item (a definition, or an item of a list inside one) whose every own word sits in an
    <Addition> that is the replacement half of a pending substitution (its ChangeId is the SubstitutionRef
    of a <Repeal RetainText="true">), and which wraps no retained <Repeal> itself, exists only as part of
    wording not yet in force: its unit is "insertion_pending". Both ways: every such source item has a
    flagged unit, and a unit flagged so whose words are those of a source list item is one of them.

    Derived from the source alone. Items are matched to units by their own letters and digits, as a
    multiset (an item with no unit of its own must be inside a parent's `pending_text`), since a list item has no id of its own; a flagged unit that matches no list item (a whole
    provision pair, flagged by its number) is outside this check."""
    refs = {r.get("SubstitutionRef") for r in root.iter(f"{NS}Repeal") if r.get("RetainText") == "true" and r.get("SubstitutionRef")}
    parents = {id(child): parent for parent in root.iter() for child in parent}
    quoted = {f"{NS}Commentary", f"{NS}ExplanatoryNotes", f"{NS}BlockAmendment"}
    lists = (f"{NS}UnorderedList", f"{NS}OrderedList")

    def replacement_text(element):
        if element.tag == f"{NS}Addition" and element.get("ChangeId") in refs and not any(
            r.get("RetainText") == "true" for r in element.iter(f"{NS}Repeal")
        ):
            return ["".join("".join(element.itertext()).split())]
        return [t for child in element for t in replacement_text(child)]

    in_source, pending_in_source = Counter(), Counter()
    for item in root.iter(f"{NS}ListItem"):
        if any(a.tag in quoted for a in _ancestors(item, parents)):
            continue
        own = [child for para in item.findall(f"{NS}Para") for child in para if child.tag not in lists]
        words = "".join(_pending_words(" ".join("".join(c.itertext()) for c in own)))
        if not words:
            continue
        in_source[words] += 1
        whole = "".join("".join("".join(c.itertext()).split()) for c in own)
        if refs and whole and whole == "".join(t for c in own for t in replacement_text(c)):
            pending_in_source[words] += 1
    flagged = Counter()

    def walk(node, under_pending):
        # a unit below an insertion_pending unit is covered by it (a provision pair flagged by its number)
        if isinstance(node, dict):
            if "id" in node and "text" in node and node.get("status") == "insertion_pending" and not under_pending:
                words = "".join(_pending_words(f"{node.get('text', '')} {node.get('trailing_text', '')}"))
                if words in in_source:
                    flagged[words] += 1
            below = under_pending or node.get("status") == "insertion_pending"
            for value in node.values():
                walk(value, below)
        elif isinstance(node, list):
            for value in node:
                walk(value, under_pending)

    walk(data.get("articles", []), False)
    walk(data.get("annexes", []), False)
    # a pending item with no flagged unit of exactly its words is acceptable only where its words are served
    # inside a pending unit: its parent's `pending_text` (a replacement list under an amended_pending definition:
    # RAO art 60B(3) "credit agreement"), or the text of an insertion_pending unit that carries it with the
    # words beside it (a nested list read into its definition, FSMA s 131AB(1); a trailing ", or", Companies Act s 445(7))
    blob = " ".join("".join(_pending_words(n["pending_text"])) for n in _iter_pending_nodes(data))
    blob += " " + " ".join(
        "".join(_pending_words(f"{n.get('text', '')} {n.get('trailing_text', '')}"))
        for n in _iter_text_nodes(data) if n.get("status") == "insertion_pending"
    )
    wrong = sorted(
        w for w in in_source
        if flagged[w] > pending_in_source[w]
        or (flagged[w] < pending_in_source[w] and w not in blob)
    )
    if wrong:
        return [
            f"{len(wrong)} list item wording(s) whose insertion_pending status does not match the source "
            f"(an item wholly inside a pending replacement is insertion_pending, no other list item is), "
            f"e.g. {[w[:40] for w in wrong[:5]]}"
        ]
    return []


def _whole_item_retained(item) -> bool:
    """Every own word of a list item sits in <Repeal RetainText="true"> (see sources.uk.clml)."""
    total, covered = [], []
    for para in item.findall(f"{NS}Para"):
        for child in para:
            if child.tag in (f"{NS}UnorderedList", f"{NS}OrderedList"):
                continue
            total.append("".join("".join(child.itertext()).split()))
            covered.extend(
                "".join("".join(r.itertext()).split()) for r in child.iter(f"{NS}Repeal") if r.get("RetainText") == "true"
            )
    return bool("".join(total)) and "".join(total) == "".join(covered)


def _ancestors(element, parents):
    while id(element) in parents:
        element = parents[id(element)]
        yield element


def _pending_words(text) -> list[str]:
    """Words with their punctuation taken off: where a replaced span left out, "(7) , the" and "(7), the" differ."""
    return [w for w in (re.sub(r"\W", "", w) for w in _unit_words(text)) if w]


def _iter_pending_nodes(data):
    """Every Article, Paragraph and Point (`pending_text` field) under articles or annexes, and every
    glossary entry."""
    def walk(node):
        if isinstance(node, dict):
            if "pending_text" in node:
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    yield from walk(data.get("articles", []))
    yield from walk(data.get("annexes", []))


# Ids the parser or the source gives a unit that legitimately repeats another unit's label: a repeated
# printed number ("<id>n", "<id>n2"), a repeated source id ("<id>-dup2"), unnumbered prose inside a
# provision ("<id>-text-2"), a bare-<P> wrapper ("<scope>-wrapper1", cited as its Part). The part before the
# suffix must itself be a served id (except a numbered "<id>nK" twin), so a stray id that merely ends in "n" is not excused.
_UK_REPEAT_ID = re.compile(r"(?:n\d*|-dup\d+|-text-\d+|-wrapper\d+)$")


def _invariant_uk_labels(data) -> list[str]:
    problems = []
    units = list(_iter_units(data))
    served = {node["id"] for node in units}
    by_label = {}
    for node in units:
        label = node.get("label") or ""
        if "()" in label:
            problems.append(f"{node['id']}: label {label!r} has empty brackets (an unnumbered item cited as if numbered)")
        by_label.setdefault(label, set()).add(node["id"])
        numbered = re.search(r", definition (\d+)$", label)
        if numbered and re.search(r"-def\d+(?:-2)?$", node["id"]) and not re.search(rf"-def{numbered.group(1)}(?:-2)?$", node["id"]):
            problems.append(f"{node['id']}: label {label!r} numbers the definition differently from its id")

    # A schedule with no Parts and one unnumbered wrapper: the wrapper is the schedule's own words.
    own_words = set()
    for annex in data.get("annexes", []):
        same = [
            item["id"]
            for part in annex.get("parts", [])
            for item in part.get("items", [])
            if item.get("label") == annex.get("label") and not item.get("key")
        ]
        if len(same) == 1:
            own_words.update(same)

    def repeat(unit_id):
        if unit_id in own_words:
            return True
        found = _UK_REPEAT_ID.search(unit_id)
        if not found:
            return False
        numbered_twin = re.search(r"n\d+$", unit_id)  # "<id>n1", "<id>n2": every occurrence is keyed, none is bare
        return bool(numbered_twin) or unit_id[: found.start()] in served

    clashes = {}
    for label, ids in by_label.items():
        if not label:
            continue
        organic = [i for i in sorted(ids) if not repeat(i)]
        if len(organic) > 1:
            clashes[label] = organic
    if clashes:
        label = next(iter(clashes))
        problems.append(
            f"{len(clashes)} label(s) are carried by more than one unit that is not a generated repeat, "
            f"e.g. {label!r}: {clashes[label][:4]}"
        )
    return problems


_QUOTE_GLYPHS = "‘’‛“”\"'"


def _in_table_cell(element, parents) -> bool:
    """True when `element` sits inside an XHTML table cell (matched by local name, as the parser does)."""
    node = element
    while id(node) in parents:
        node = parents[id(node)]
        if node.tag.split("}")[-1] in ("td", "th"):
            return True
    return False


def _expected_part_label(number: str) -> str:
    """The printed Part number as a label: first word capitalised, the rest as printed.
    Written independently of the parser's helper so a shared mistake cannot hide."""
    return re.sub(r"^\S+", lambda m: m.group().capitalize(), " ".join(number.split()))


def _invariant_schedule_order(root, data) -> list[str]:
    """Each schedule Part's items (P1 paragraphs and bare-<P> wrappers) are
    emitted in document order, under the key the exporter gives them.

    Compared per Part, as the sequence of emitted keys against the keys the
    source implies: the n-th source use of an id is keyed with sources.uk.clml
    dup_id, so two items sharing a source id cannot be swapped unseen. An
    id-less wrapper has only a generated key, so it is compared as a
    placeholder: its position among the other items is checked, not which of
    several id-less wrappers is which. A schedule count mismatch fails too.
    """
    known = source_ids(root)
    uses = Counter()
    nth = {}  # element -> which use of its id this is, in document order
    for e in root.iter():
        if e.get("id") and (e.tag in _PROVISION_TAGS or e.tag == f"{NS}P"):
            uses[e.get("id")] += 1
            nth[e] = uses[e.get("id")]

    def key(e):
        eid = e.get("id")
        if not eid:
            return "<wrapper>"
        return eid if nth.get(e, 1) == 1 else dup_id(eid, nth[e])

    schedules = [s for s in root.iter(f"{NS}Schedule") if s.get("id")]
    annexes = data.get("annexes", [])
    if len(schedules) != len(annexes):
        return [f"schedule order: source has {len(schedules)} schedule(s), output has {len(annexes)}"]
    commentaries = build_commentary_index(root)
    problems = []
    for schedule, annex in zip(schedules, annexes):
        body = schedule.find(f"{NS}ScheduleBody")
        if body is None:
            continue
        printed = _schedule_number(schedule)[1]
        parts_src = body.findall(f"{NS}Part")
        containers = parts_src or [body]
        labels = []
        for part in parts_src:
            number = _text(part.find(f"{NS}Number"))
            labels.append(f"{printed}, {_expected_part_label(number)}" if number else printed)
        labels = labels or [printed]
        if parts_src and _stray_prose(body, commentaries, skip_wrappers={"Part"})[0]:
            labels.append(printed)  # prose beside the Parts gets its own, item-less Part
        parts = annex.get("parts", [])
        if [p.get("label") for p in parts] != labels:
            problems.append(
                f"schedule {schedule.get('id')}: parts are not in source order "
                f"(source {labels}, output {[p.get('label') for p in parts]})"
            )
            continue
        for container, part in zip(containers, parts):
            wrappers = {id(w) for w in provision_wrappers(container)}
            expected = [
                key(e)
                for e in container.iter()
                if (e.tag == f"{NS}P1" and e.get("id")) or id(e) in wrappers
            ]
            emitted = [
                item["id"] if source_id_of(item["id"], known) in known else "<wrapper>"
                for item in part.get("items", [])
            ]
            if emitted != expected:
                problems.append(
                    f"schedule {schedule.get('id')} ({part.get('label')}): items are not in "
                    f"source order (source {expected[:6]}..., output {emitted[:6]}...)"
                )
                continue  # sub-points are only paired once the items are
            sources = [
                e
                for e in container.iter()
                if (e.tag == f"{NS}P1" and e.get("id")) or id(e) in wrappers
            ]
            for element, item in zip(sources, part.get("items", [])):
                _subpoint_order(element, item, key, known, f"schedule {schedule.get('id')} ({part.get('label')})", problems)
    return problems


def _subpoint_order(element, point, key, known, where, problems):
    """Sub-points of one schedule item, at every depth, in source order.

    The source children are read the way the parser reads them (a wrapper's
    own provisions; otherwise the provisions inside the PNpara containers).
    A sub-point with no source id compares as a placeholder, as an id-less
    wrapper does. A level that is out of order is reported and not descended
    into, since its children can no longer be paired."""
    if element.tag == f"{NS}P":
        children = [c for c in _child_provisions(element) if c.get("id")]
    else:
        tag = _para_container_tag(element)
        children = _child_provisions(_para_children(element, tag)) if tag else []
    expected = [key(c) if c.get("id") else "<unkeyed>" for c in children]
    # a glossary list's items are Points of their own (see _invariant_definition_lists), not nested provisions
    subs = [s for s in point.get("sub_points", []) if not s["id"].startswith(point["id"] + "-def")]
    emitted = [sub["id"] if source_id_of(sub["id"], known) in known else "<unkeyed>" for sub in subs]
    if emitted != expected:
        problems.append(
            f"{where}: sub-points of {point.get('id')} are not in source order "
            f"(source {expected[:6]}..., output {emitted[:6]}...)"
        )
        return
    for child, sub in zip(children, subs):
        _subpoint_order(child, sub, key, known, where, problems)


def _grouped_text_nodes(ids, data):
    """(emitted nodes, source elements) per source id. A source id the
    document repeats is emitted once per element (the later ones keyed
    "-dup<n>", see sources.uk.clml.source_id_of), so a group can hold several."""
    groups = {}
    for node in _iter_text_nodes(data):
        key = source_id_of(node.get("source_id") or node.get("id") or "", ids)
        if ids.get(key):
            groups.setdefault(key, []).append(node)
    for key, nodes in groups.items():
        yield nodes, ids[key]


def _unmatched(nodes, candidates, fits):
    """The nodes that do not fit their source. Every node must fit some
    candidate element; where the source repeats an id, the emitted uses must
    also fit DIFFERENT elements, so a twin whose text was replaced by its
    sibling's is caught even though it fits the sibling's element, and a use
    beyond the number of source elements (an invented citable provision) is
    reported.

    Residuals, by design: two twins whose texts are swapped with each other
    still fit one element each and pass (pairing the n-th emitted use with the
    n-th source element would catch it, but emitted order is only document
    order for schedule paragraphs, see sources/uk/README.md), and the assignment search is
    factorial in the number of uses of one id, which is two or three in
    practice.
    """
    options = [[i for i, element in enumerate(candidates) if fits(node, element)] for node in nodes]
    bad = [node for node, option in zip(nodes, options) if not option]
    if len(nodes) > len(candidates):
        return bad + [node for node in nodes[len(candidates):] if node not in bad]
    if bad or len(nodes) == 1:
        return bad

    def place(k, used):
        return k == len(nodes) or any(
            i not in used and place(k + 1, used | {i}) for i in options[k]
        )

    return [] if place(0, frozenset()) else list(nodes)


def _reconstructible(node, element) -> bool:
    words = _unit_words(node.get('text', ''), node.get('trailing_text', ''))
    markers = _expected_markers(element)
    return _is_subsequence([w for w in words if w not in markers], _source_words(element))


def _covers(node, element) -> bool:
    words = _unit_words(node.get('text', ''), node.get('trailing_text', ''))
    return _is_subsequence(_WORD_RE.findall(_own_reference_render(element)), words)


def _invariant_6_no_invention(root, data) -> list[str]:
    """Every provision's text + trailing_text must be built only from words
    that exist, as whole words, somewhere in its source subtree (in order)
    — after tokenizing so ';'/'|' act as word boundaries rather than
    characters that must line up (see _WORD_RE) and filtering out only the
    "(n)" marker tokens THIS SPECIFIC element's source actually justifies
    (see _expected_markers) — not any "(word)"-shaped token anywhere in the
    output. An earlier version filtered unconditionally via a blind regex;
    that let a node whose real content had been replaced by marker-shaped
    text with no corresponding source structure empty out to nothing and
    vacuously pass. Scoping the filter to genuinely-expected markers closes
    that hole: an unjustified "(a)"/"(b)"/"(c)" survives into output_words
    and almost certainly fails to match anything in the source.

    What this catches: two source text fragments spliced together with no
    separator, producing a word absent from the source (the real historical
    bug, "ethe person" glued from a Pnumber "e" and a body-text "the
    person..."). Proven by test_invariant_6_catches_glued_text.

    What this does NOT catch, on its own: OMISSION. A parser that drops an
    entire clause from the middle of a paragraph, leaving real text on both
    sides, produces a shorter but still valid subsequence of the source —
    this check alone would pass it. That is exactly what
    _invariant_6_coverage exists to catch; see its docstring. This function
    also cannot catch corruption that reorders or substitutes one real word
    for another real word already present in the same subtree (a word-level
    subsequence check only detects invention, not identity swaps), a
    genuine invented word that happens to coincide with a word already
    present elsewhere in the same subtree, or invention landing exactly on
    a ';'/'|' boundary (deliberately treated as unverifiable — no
    character-level way exists to tell an inserted list/table separator
    from a genuine one already in the text). It also cannot verify
    AnnexPart-level trailing_text with no id-bearing source element to
    compare against (a bare stray <P> with no id) — invariant 7 covers that
    content's presence, not its exact wording.
    """
    ids = _id_map(root)
    problems = []
    bad = []

    # A match against ANY candidate is enough for an id used once; an id the
    # source repeats is emitted once per element, and each emitted use must
    # match a DIFFERENT element (see _unmatched).
    for nodes, candidates in _grouped_text_nodes(ids, data):
        bad.extend(n["id"] for n in _unmatched(nodes, candidates, _reconstructible))

    if bad:
        problems.append(
            f"{len(bad)} provision(s) have text not reconstructible from their "
            f"source subtree (possible node-gluing corruption), e.g. {bad[:10]}"
        )
    return problems


def _invariant_6_coverage(root, data) -> list[str]:
    """Every word belonging to a provision's OWN source text — its subtree
    minus any nested provision that carries its own id, which is accounted
    for by THAT provision's own coverage check, not this one — must appear,
    in order, somewhere in this provision's own output text
    (text + trailing_text). This is the reverse direction from
    _invariant_6_no_invention: that function proves the output invents
    nothing; this one proves it omits nothing, which a subsequence check in
    only one direction cannot do — a parser that silently drops a clause
    from the middle of a paragraph, leaving real text on both sides, still
    produces a valid (just shorter) subsequence of the source, and would
    sail through the no-invention check alone.

    Exact, not threshold-based: expected words must be a full subsequence
    of the node's own output words, with no tolerance for a missing run —
    any run of dropped words, however short, fails the check where it
    starts. The reference (_own_reference_render) generates the literal
    "(n) " marker text for an id-less quoted provision, matching exactly
    what the real renderer produces for it, so — unlike the no-invention
    direction — no separate marker-tolerance step is needed: an
    _own_reference_render token and the real output token line up exactly
    when nothing was dropped.

    What this catches: a clause, sentence, or entire quoted sub-provision's
    body silently deleted from a provision's own text while its
    surrounding words survive — proven by
    test_invariant_6_coverage_catches_a_deleted_clause. It also independently
    catches the case a scoped no-invention filter alone cannot: a node
    whose real content was replaced by marker-shaped text with nothing
    behind it (see test_invariant_6_reports_a_marker_only_node) fails HERE
    because the real quoted body's words are simply absent from the
    output, not merely masked by a filter — proven by that same test.

    What this does NOT catch: the same ';'/'|' boundary blind spot as the
    no-invention check (a dropped run landing entirely on a semicolon/pipe
    boundary is unverifiable, for the same character-level ambiguity
    reason), a word-for-word SUBSTITUTION (replacing a dropped clause with
    an equal-length run of different words leaves nothing "missing" to
    detect), and — like the no-invention check — AnnexPart-level
    trailing_text with no id-bearing source element to compare against.
    """
    ids = _id_map(root)
    problems = []
    bad = []

    for nodes, candidates in _grouped_text_nodes(ids, data):
        bad.extend(n["id"] for n in _unmatched(nodes, candidates, _covers))

    if bad:
        problems.append(
            f"{len(bad)} provision(s) have source text unaccounted for in "
            f"their own output (possible mid-provision omission), e.g. {bad[:10]}"
        )
    return problems


def _iter_units(data):
    """Every emitted Article, Paragraph, Point and Annex, except a Paragraph
    that is an Article's only unnumbered paragraph and shares its id by
    convention."""
    def visit(node, parent_id=None):
        if isinstance(node, dict):
            node_id = node.get("id")
            if "id" in node and any(k in node for k in ("text", "paragraphs", "parts", "type")):
                if not ("points" in node and node_id and node_id == parent_id):
                    yield node
            for key, value in node.items():
                yield from visit(value, node_id if key == "paragraphs" else None)
        elif isinstance(node, list):
            for value in node:
                yield from visit(value, parent_id)

    yield from visit(data.get("articles", []))
    yield from visit(data.get("annexes", []))


def _invariant_ids(data) -> list[str]:
    empty, seen, duplicated = [], set(), set()
    for node in _iter_units(data):
        if not node["id"]:
            empty.append((node.get("label") or node.get("text") or "")[:40])
        elif node["id"] in seen:
            duplicated.add(node["id"])
        else:
            seen.add(node["id"])
    problems = []
    if empty:
        problems.append(f"{len(empty)} emitted unit(s) have an empty id, e.g. {empty[:5]}")
    if duplicated:
        problems.append(
            f"{len(duplicated)} emitted id(s) are used by more than one unit, "
            f"e.g. {sorted(duplicated)[:5]}"
        )
    return problems


def _point_words(point):
    """Words of a Point's own text, its sub_points in order, then its trailing text."""
    words = _unit_words(point.get("text", ""))
    for sub in point.get("sub_points", []):
        words.extend(_point_words(sub))
    words.extend(_unit_words(point.get("trailing_text", "")))
    return words


def _undotted(words):
    return [w for w in (w.strip(".") for w in words) if w]


def _definition_lists_of(element):
    return [
        child
        for para in element
        if _PARA_LOCALNAME_RE.match(para.tag.split("}")[-1])
        for child in para
        if is_definition_list(child)
    ]


def _invariant_definition_lists(root, data) -> list[str]:
    """A <UnorderedList Class="Definition"> directly inside a provision is emitted
    as one Point per item, ids "<provision id>-def<n>" (sources.uk.clml), and its
    words leave the provision's own text (_own_reference_render). Those Points
    have no source element of their own, so the per-element checks cannot see
    them. This one compares, per provision, the words of all its definition
    Points (text, nested sub_points, trailing text, in order) with the words of
    the source lists: they must be the same sequence, so nothing is dropped,
    invented, moved or reordered, and a provision without such a list has no
    such Points."""
    ids = _id_map(root)
    bad = []
    for node in _iter_text_nodes(data):
        key = source_id_of(node.get("source_id") or node.get("id") or "", ids)
        elements = [e for e in ids.get(key, []) if e.tag in _PROVISION_TAGS]
        if not elements:
            continue
        prefix = node["id"] + "-def"
        children = node.get("points", []) + node.get("sub_points", [])
        actual = [w for p in children if p["id"].startswith(prefix) for w in _point_words(p)]

        def fits(element, actual=actual):
            expected = [
                w for lst in _definition_lists_of(element) for w in _WORD_RE.findall(_reference_render(lst))
            ]
            # Dot fill (". . ." left where words were repealed) is compared as nothing:
            # the reference glues a lone "." to the word before it, separate Points cannot.
            return _undotted(expected) == _undotted(actual)

        if not any(fits(e) for e in elements):
            bad.append(node["id"])
    if bad:
        return [
            f"{len(bad)} provision(s) have a definition list whose emitted Points do not "
            f"match the source list's words, e.g. {bad[:10]}"
        ]
    return []


def _provision_text_segments(element):
    """The text a provision carries outside its numbered subsections, as
    {number of subsections before it: [source elements]}. The parser makes
    one unit per entry (sources.uk.clml._with_provision_text)."""
    sequence = _para_children(element, f"{NS}P1para")
    if not any(child.tag == f"{NS}P2" for child in sequence):
        return {}  # no subsections: the provision is one unnumbered paragraph, no units
    segments, boundary = {}, 0
    for child in sequence:
        if child.tag == f"{NS}P2":
            boundary += 1
        elif child.tag not in _PROVISION_TAGS:
            segments.setdefault(boundary, []).append(child)
    return {
        b: elements
        for b, elements in segments.items()
        if any("".join(e.itertext()).strip() for e in elements)  # as the parser: punctuation alone is text
    }


def _invariant_6_provision_text(root, data) -> list[str]:
    """Text a provision carries OUTSIDE its numbered subsections (a lead-in, a
    closing sentence, a formula or table among them) is emitted as unnumbered
    "<provision id>-text-<n>" Paragraphs placed between the subsections where
    it sits (sources.uk.clml._with_provision_text). Those units have no source
    element of their own, so the checks that map one node to one source
    element cannot see them. Each is checked against the source text between
    the SAME two neighbouring subsections: it must hold all of those words in
    order (nothing dropped) and only words from that stretch of the source, in
    order (nothing invented, nothing borrowed from a subsection or moved from
    elsewhere), and a stretch with such text must have exactly one unit.
    """
    ids = _id_map(root)
    groups = {}
    for article in data.get("articles", []):
        key = source_id_of(article["id"], ids)
        if any(e.tag == f"{NS}P1" for e in ids.get(key, [])):
            groups.setdefault(key, []).append(article)
    bad = []
    for key, articles in groups.items():
        elements = [e for e in ids[key] if e.tag == f"{NS}P1"]
        bad.extend(
            a["id"] for a in _unmatched(articles, elements, lambda a, e, key=key: _text_units_fit(a, e, key))
        )
    if bad:
        return [
            f"{len(bad)} provision(s) have text outside their subsections that is "
            f"dropped, moved or not in the source, e.g. {bad[:10]}"
        ]
    return []


def _text_units_fit(article, element, key) -> bool:
    """Does `article`'s set of "<id>-text-<n>" units match the text `element`
    carries between its subsections? Units are the article's own, so a keyed
    twin ("X-dup2") is checked against its own source element."""
    prefix = f"{key}-text-"
    units, boundary = {}, 0
    for paragraph in article.get("paragraphs", []):
        if paragraph["id"].startswith(prefix) and not paragraph["number"]:
            if boundary in units:
                return False  # one unit per stretch
            units[boundary] = paragraph
        else:
            boundary += 1
    segments = _provision_text_segments(element)
    return set(segments) == set(units) and all(_unit_matches(units[b], segments[b]) for b in segments)


def _unit_matches(unit, elements) -> bool:
    output_words = _unit_words(unit.get('text', ''), unit.get('trailing_text', ''))
    expected = [w for e in elements for w in _WORD_RE.findall(_own_reference_render(e))]
    markers = set().union(*(_expected_markers(e) for e in elements))
    reference = [w for e in elements for w in _source_words(e)]
    return _is_subsequence(expected, output_words) and _is_subsequence(
        [w for w in output_words if w not in markers], reference
    )


def _iter_text_nodes(data):
    """Every Paragraph/Point-shaped dict (has "id" and "text") anywhere
    under articles or annexes, found recursively."""
    def walk(node):
        if isinstance(node, dict):
            if "id" in node and "text" in node:
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    yield from walk(data.get("articles", []))
    yield from walk(data.get("annexes", []))


def _invariant_7(root, data) -> list[str]:
    """No structural unit may be wholly empty unless its source subtree is
    genuinely empty too (a fully repealed provision/schedule is legitimate;
    silently dropped content is not — see the Money Laundering Regulations
    Schedule 1 case in the task report). Recurses into Points/sub_points at
    every nesting depth, not just the top-level Article/Paragraph/AnnexPart
    shapes — a Point can be exactly as silently empty as a Paragraph."""
    problems = []
    ids = _id_map(root)

    def check_points(points):
        for point in points:
            if _is_empty_point(point):
                p_element = ids.get(point.get("source_id") or point.get("id"), [None])[0]
                source_len = _own_text_len(p_element) if p_element is not None else 0
                if source_len > 0:
                    problems.append(
                        f"point {point.get('id')!r} has no text, sub_points or "
                        f"trailing_text but its source subtree has {source_len} "
                        f"character(s) of text"
                    )
            check_points(point.get("sub_points", []))

    for article in data.get("articles", []):
        element = ids.get(article.get("id"), [None])[0]
        paragraphs = article.get("paragraphs", [])
        if not paragraphs:
            source_len = _own_text_len(element) if element is not None else 0
            if source_len > 0:
                problems.append(
                    f"article {article.get('id')!r} has zero paragraphs but its "
                    f"source subtree has {source_len} character(s) of text"
                )
            continue
        for paragraph in paragraphs:
            if _is_empty_paragraph(paragraph):
                p_element = ids.get(paragraph.get("id"), [None])[0]
                source_len = _own_text_len(p_element) if p_element is not None else 0
                if source_len > 0:
                    problems.append(
                        f"paragraph {paragraph.get('id')!r} has no text, points or "
                        f"trailing_text but its source subtree has {source_len} "
                        f"character(s) of text"
                    )
            check_points(paragraph.get("points", []))

    for annex in data.get("annexes", []):
        parts = annex.get("parts", [])
        has_items = any(part.get("items") for part in parts)
        has_trailing = any(part.get("trailing_text") for part in parts)
        has_table = bool(annex.get("data_table"))
        if not (has_items or has_trailing or has_table):
            element = ids.get(annex.get("id"), [None])[0]
            source_len = _schedule_body_text_len(element) if element is not None else 0
            if source_len > 0:
                problems.append(
                    f"annex {annex.get('id')!r} has no items, data_table or "
                    f"trailing text but its source schedule body has "
                    f"{source_len} character(s) of text"
                )
        for part in parts:
            check_points(part.get("items", []))

    return problems


def _is_empty_paragraph(paragraph) -> bool:
    return (
        not paragraph.get("text")
        and not paragraph.get("points")
        and not paragraph.get("trailing_text")
    )


def _is_empty_point(point) -> bool:
    return (
        not point.get("text")
        and not point.get("sub_points")
        and not point.get("trailing_text")
    )


def _own_text_len(element) -> int:
    """Text length of `element`'s subtree, excluding its own <Pnumber> (a
    lone provision number like "5" is not content)."""
    if element is None:
        return 0
    parts = []
    if element.text:
        parts.append(element.text)
    for child in element:
        if child.tag.split("}")[-1] == "Pnumber":
            if child.tail:
                parts.append(child.tail)
            continue
        parts.append(" ".join(child.itertext()))
        if child.tail:
            parts.append(child.tail)
    return len(_clean(" ".join(parts)))


def _schedule_body_text_len(schedule_element) -> int:
    """Text length of a <Schedule>'s <ScheduleBody>, excluding the
    schedule's own title/number (a schedule with just a title is empty)."""
    if schedule_element is None:
        return 0
    body = schedule_element.find(f"{NS}ScheduleBody")
    if body is None:
        return 0
    return len(_clean(" ".join(body.itertext())))
