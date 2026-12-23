"""Mechanical completeness checks for a parsed UK document.

CLML states its own provision count in the root NumberOfProvisions
attribute and gives every provision a stable id, which together let us
*prove* a parse lost nothing rather than sampling it. That is why the UK
side has no LLM QA fan-out equivalent to the EU one.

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
import json
import re
from pathlib import Path
from bisect import bisect_right
from collections import Counter
from contextlib import contextmanager

from common.narrative_pdf import _parse_repair, tidy
from common.narrative import (
    SPACED_DASH, _slug, join_pieces, live_position, next_suffix, point_label, restart_ns, restart_prefix, sequence, split, successor,
)

from sources.ca.definitions import inline_terms, is_repealed_text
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

_WHITESPACE_RE = re.compile(r"\s+")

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
    spans, replacements = set(), set()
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


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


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
    label_terms = set()
    no_body = set()
    for t in root.iter(f"{NS}Term"):
        term = " ".join("".join(t.itertext()).split())
        if term and _is_own_term(t):
            body = definition_body(t, parents, commentaries)
            if body is None:
                no_body.add(term)
            if body is not None and is_real_definition(body, term):
                if is_placeholder_label(t, parents):
                    label_terms.add(term)
                else:
                    source_terms.add(term)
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
    missing_terms = source_terms - output_terms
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
        spans, replacements = {}, {}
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


# --- Sweden -----------------------------------------------------------------
#
# sources/se maps a THIRD PARTY's tree (lagen.nu) onto the schema, and the
# gateway adapter flattens that again. That two-step gap can hide silent
# content loss — text present in the source,
# absent from what `get`/`search` serve, with every count still reconciling —
# and verify_pdf.py cannot see it: it checks lagen.nu's artifact, not our
# mapping of it. This check closes the gap at the only place it can be
# closed: source tree in, served units out.

# lagen.nu's own editorial notes ("Har upphävts genom ..."), not the
# instrument's text. Excluded by name so the exclusion is visible, not by a
# type filter buried in a walker — that is how the first loss hid.
SE_UNCHECKED_TYPES = frozenset({"redaktionell"})


# Documents that still serve the same provision label twice outside the one
# legitimate case (a pending-amendment twin, carrying `in_force_from`/`ceases`).
# Each is a lagen.nu misparse that is NOT a list-item fragment (those are
# folded by sources/se/artifact.py, issue #23). The JSON file pins, per
# document, each duplicated label and how many times it is served; any new
# label, or a higher count, fails. Shrink it as they are fixed.
SE_KNOWN_DUPLICATE_LABELS = json.loads(
    (Path(__file__).with_name("se_known_duplicate_labels.json")).read_text(encoding="utf-8")
)


def check_se_document(artifact, units) -> list[str]:
    """Every text-bearing node in the lagen.nu tree must appear in what the
    gateway serves for the document. Containment, not counts: the second
    loss was 1M characters that existed in the export under a key the
    adapter never read, which any count of the export would have passed.

    `units` is `gateway.adapters.se.provisions(document_id)`. Empty == proved,
    within what this looks for: it cannot see reordering or duplication of
    text, and `grafik` nodes (no text) are counted by the mapper, not here.

    It also requires every served id to be unique and built from something:
    provisions with no source id once gave their children ids such as
    `NoneS1`, shared by every such unit in the document (issue #19), so an id
    lookup could return the wrong provision while every text check passed.
    """
    from sources.se.nodes import iter_nodes, node_text

    served = _clean(
        " ".join(
            str(u.get(key) or "") for u in (units or []) for key in ("text", "label", "title")
        )
    )
    problems = []
    id_counts = Counter(str(u.get("id")) for u in units or [])
    for unit_id, count in id_counts.items():
        if unit_id == "" or "None" in unit_id:
            problems.append(f"id {unit_id!r} is built from a missing source id")
        if count > 1:
            problems.append(f"id {unit_id!r} is shared by {count} units")
    # One label, one provision. A repeat is a misparse that serves a fragment
    # as a provision of its own (issue #23: list items read as a new paragraf).
    # A pending-amendment twin legitimately repeats its label and carries the
    # date that tells the two apart, so units with a date are exempt.
    for u in units or []:
        # A repealed stub is cited by its printed number; a list position
        # standing in for it (number "353" on "13 kap.") is not that number.
        if u.get("type") == "upphavd" and str(u.get("number") or "") not in str(u.get("label") or ""):
            problems.append(f"repealed stub {u.get('label')!r} has number {u.get('number')!r}")
        for key in ("label", "number"):
            if "None" in str(u.get(key) or ""):
                problems.append(f"{key} {u.get(key)!r} is built from a missing source value")
                break
    label_counts = Counter(
        u.get("label")
        for u in units or []
        if u.get("type") == "paragraf" and not u.get("in_force_from") and not u.get("ceases")
    )
    repeated = {label: n for label, n in label_counts.items() if n > 1}
    document_id = (artifact.get("uri") or "").replace("https://lagen.nu/", "")
    known = SE_KNOWN_DUPLICATE_LABELS.get(document_id, {})
    unknown = {label: n for label, n in repeated.items() if n > known.get(label, 0)}
    if unknown:
        problems.append(
            f"{len(unknown)} provision labels are served more often than the known "
            f"duplicates allow (or are new): {dict(sorted(unknown.items())[:5])}"
        )
    # Transitional provisions ride on `amendments`, not `structure` — a walk
    # of the tree alone would never notice them dropped.
    roots = [artifact.get("structure") or []]
    roots.extend(a.get("content") or [] for a in artifact.get("amendments") or [])
    for node, _page in iter_nodes(roots):
        if node.get("type") in SE_UNCHECKED_TYPES:
            continue
        text = _clean(node_text(node))
        if text and text not in served:
            problems.append(
                f"unserved {node.get('type')!r} text (id={node.get('id')}, "
                f"{len(text)} chars): {text[:80]!r}"
            )
    if not units and problems:
        problems.insert(0, "document serves NO units at all")
    return problems


# --- Canada (Justice Canada LIMS XML) -------------------------------------
#
# Canadian Acts and regulations carry no declared provision count, but they do
# carry a clean node tree, so the check is containment in both directions per
# node, and ORDER-SENSITIVE: the word SEQUENCE a source node owns (its labels,
# marginal note, <Text>, continued text, historical note, footnote and formula
# text, NOT its child nodes') must equal the word sequence of the served node
# that came from it, and the served nodes must come in the source's document
# order (the per-node records are compared position by position). A dropped
# span, an injected span, a span moved to another node, two words swapped inside
# one node, a word replaced by a sibling's word and two reordered subsections
# each change a record. Schedules are compared node by node too: per part title,
# per part trailing text, per part amendment note, then one record per item,
# provision, nested point and table row, in document order; and every CALS
# table's cells must appear in the structured `tables` of the part, row by row,
# cell by cell, in order, with every spanning cell recorded. Quoted text of an
# amending bill (<AmendedText>, <SectionPiece>) is compared as one ordered
# record. Exclusions, by name: <Identification> (carried as document metadata;
# only the titles and the reader's note are compared), <RecentAmendments>
# (counted against document.recent_amendments) and the
# BillHistory/Chapter/ConsolidationDate metadata. What it still cannot see: a
# node moved to a different PARENT while keeping the same position in document
# order (nesting level is not compared: the parser lifts <Definition>s and
# lead <Text> out to sibling paragraphs, so depth differs from the source by
# design); the position of words inside one quoted block relative to that block's
# own children; and a substitution that the source itself repeats at the same
# place in a node of identical text (identical siblings are indistinguishable).

_CA_NODE_TAGS = frozenset(
    {"Section", "Subsection", "Paragraph", "Subparagraph", "Clause", "Subclause", "Definition", "Item", "Provision",
     "Heading"}
)
# Quoted text of an amending bill: one ordered record, never split into nodes.
_CA_QUOTED_TAGS = frozenset({"AmendedText", "SectionPiece"})
_CA_WORD = re.compile(r"\w+")
_CA_SCHEDULE_WORD = re.compile(r"^\s*schedule\b", re.I)


def _ca_tokens(*texts) -> tuple:
    """The words of the texts, in order (case-folded, punctuation dropped)."""
    return tuple(w for t in texts if t for w in _CA_WORD.findall(t.lower()))


_CA_INLINE = frozenset(
    {"XRefExternal", "XRefInternal", "DefinedTermEn", "DefinedTermFr", "DefinitionRef", "DefinitionEnOnly",
     "Language", "Emphasis", "Repealed", "FootnoteRef"}
)


def _ca_blocks(element, drop_schedule_word=False, in_heading=False) -> list:
    """The element's text as blocks: a node whose children are all inline markup is one block,
    joined with no separator (the source's own spacing), anything else is split into its children."""
    if drop_schedule_word and element.tag == "Label" and in_heading:
        return [_CA_SCHEDULE_WORD.sub("", "".join(element.itertext()))]
    if all(c.tag in _CA_INLINE for c in element):
        return ["".join(element.itertext())]
    out = [element.text or ""]
    heading = in_heading or element.tag == "ScheduleFormHeading"
    for child in element:
        out += _ca_blocks(child, drop_schedule_word, heading)
        out.append(child.tail or "")
    return out


def _ca_source_text(element, drop_schedule_word=False) -> str:
    return " ".join(_ca_blocks(element, drop_schedule_word))


_CA_LIST_LEVELS = frozenset({"Paragraph", "Subparagraph", "Clause", "Subclause", "List"})


def _ca_interrupting(node) -> list:
    """The <Continued...> children printed BETWEEN two list items of the node ("together with"): the
    parser serves each as its own `interstitial` entry, after the item above it, not in `trailing_text`."""
    kids = list(node)
    return [
        c for n, c in enumerate(kids)
        if c.tag.startswith("Continued")
        and any(k.tag in _CA_LIST_LEVELS for k in kids[:n]) and any(k.tag in _CA_LIST_LEVELS for k in kids[n + 1:])
    ]


def _ca_own_words(node) -> tuple:
    """The words a source node owns: everything but its child nodes, quoted blocks, lists of items and
    the continued text that interrupts its list (a record of its own, in its place)."""
    interrupting = _ca_interrupting(node)
    kids = [c for c in node if c.tag not in _CA_NODE_TAGS and c.tag not in _CA_QUOTED_TAGS and c.tag != "List"
            and c not in interrupting]
    # Slot order, as served: label, marginal note (the source prints them in either order), the body in
    # document order, historical notes last.
    rank = {"Label": 0, "MarginalNote": 1, "HistoricalNote": 3}
    kids.sort(key=lambda c: rank.get(c.tag, 2))  # stable: the body keeps document order
    return _ca_tokens(*[_ca_source_text(c) for c in kids])


def _ca_quoted_words(node) -> tuple:
    """A quoted block as ONE ordered record: each node's own words, then its children's, depth first."""
    words = list(_ca_own_words(node))
    interrupting = _ca_interrupting(node)
    for child in node:
        if child.tag in _CA_NODE_TAGS or child.tag in _CA_QUOTED_TAGS:
            words += _ca_quoted_words(child)
        elif child.tag == "List":
            for item in child:
                words += _ca_quoted_words(item)
        elif child in interrupting:
            words += _ca_tokens(_ca_source_text(child))
    return tuple(words)


def _ca_node_records(node, records):
    """One record per node (a quoted block is one record), in document order."""
    if node.tag in _CA_QUOTED_TAGS:
        records.append(_ca_quoted_words(node))
        return records
    records.append(_ca_own_words(node))
    interrupting = _ca_interrupting(node)
    for child in node:
        if child.tag in _CA_NODE_TAGS or child.tag in _CA_QUOTED_TAGS:
            _ca_node_records(child, records)
        elif child.tag == "List":
            for item in child:
                _ca_node_records(item, records)
        elif child in interrupting:  # its own record, between the items it was printed between
            records.append(_ca_tokens(_ca_source_text(child)))
    return records


def _ca_source_records(section):
    """Per-node records for one Body <Section>, in document order."""
    return _ca_node_records(section, [])


def _ca_point_words(point) -> list:
    words = [point.get("key"), point.get("title"), point.get("text"), point.get("trailing_text")]
    words += [a.get("note") for a in point.get("amendments", [])]
    return words


def _ca_all_words(point) -> list:
    """A point and everything under it: each node's own words, then its children's, depth first."""
    out = _ca_point_words(point)
    between = _ca_between(point)
    for sub in point.get("sub_points", []):
        out += _ca_all_words(sub)
        out += between.get(sub["id"], [])
    return out


def _ca_between(node) -> dict:
    """The node's `interstitial` text, by the id of the sub-point it follows."""
    found = {}
    for item in node.get("interstitial", []):
        found.setdefault(item["after"], []).append(item["text"])
    return found


def _ca_served_points(points, records, between=None):
    """One record per served point, depth first; the owner's interstitial text is its own record, after
    the point it follows (`between`: point id -> texts)."""
    between = between or {}
    for point in points:
        if point.get("quoted"):
            records.append(_ca_tokens(*_ca_all_words(point)))
        else:
            records.append(_ca_tokens(*_ca_point_words(point)))
            _ca_served_points(point.get("sub_points", []), records, _ca_between(point))
        records += [_ca_tokens(t) for t in between.get(point["id"], [])]


def _ca_served_records(article):
    records = []
    leads = [
        p for p in article["paragraphs"]
        if not p.get("number") and p["id"].startswith(article["id"] + "-text")
    ]
    own = [(article.get("footnote_marker") or "") + (article.get("number") or ""), article.get("title")]
    for lead in leads:
        own += [lead.get("text"), lead.get("trailing_text")]
        own += [a.get("note") for a in lead.get("amendments", [])]
    own += [article.get("trailing_text")] + [a.get("note") for a in article.get("amendments", [])]
    records.append(_ca_tokens(*own))
    for paragraph in article["paragraphs"]:
        if paragraph not in leads:
            words = [paragraph.get("number"), paragraph.get("title"), paragraph.get("text"),
                     paragraph.get("trailing_text")]
            words += [a.get("note") for a in paragraph.get("amendments", [])]
            records.append(_ca_tokens(*words))
        _ca_served_points(paragraph.get("points", []), records, _ca_between(paragraph))
    return records


def _ca_heading_words(heading) -> tuple:
    return _ca_tokens(*[_ca_source_text(c) for c in heading if c.tag != "HistoricalNote"])


def _ca_notes(element) -> tuple:
    return _ca_tokens(*[_ca_source_text(n) for n in element if n.tag == "HistoricalNote"])


def _ca_source_schedule(schedule):
    """Labelled records of a source <Schedule>: its heading, then per part its title, trailing text and
    amendment notes, then one record per item/provision/nested point/table row, in document order."""
    head = next((c for c in schedule if c.tag == "ScheduleFormHeading"), None)
    records = []
    if head is not None:
        words = [" ".join(_ca_blocks(c, True, True)) for c in head if c.tag in ("Label", "TitleText")]
        records.append(("heading", _ca_tokens(*words)))
    parts = [{"title": (), "trailing": [], "amend": (), "items": []}]
    if head is not None:
        parts[0]["trailing"] += [_ca_source_text(c) for c in head if c.tag == "OriginatingRef"]

    def new_part(heading):
        parts.append({"title": _ca_heading_words(heading) if heading is not None else (), "trailing": [],
                      "amend": _ca_notes(heading) if heading is not None else (), "items": []})
        return parts[-1]

    cur = parts[0]
    for child in schedule:
        tag = child.tag
        if tag == "Heading":
            cur = new_part(child)
        elif tag == "List":
            for item in child:
                _ca_node_records(item, cur["items"])
        elif tag == "Provision":
            _ca_node_records(child, cur["items"])
        elif tag == "TableGroup":
            for sub in child:
                # a table's Caption, title and Footnote are checked against that table's own record
                # (_ca_check_tables), not folded into the part's trailing text
                if sub.tag == "table":
                    for t in sub:
                        if t.tag == "tgroup":
                            for rows in t:
                                for row in (rows if rows.tag in ("thead", "tbody") else []):
                                    cur["items"].append(_ca_tokens(*[_ca_source_text(e) for e in row]))
        elif tag == "Repealed":
            cur["trailing"].append(_ca_source_text(child))
        elif tag in ("BillPiece", "RegulationPiece"):
            for related in child:
                heading = next((c for c in related if c.tag == "Heading"), None)
                cur = new_part(heading)
                for sub in related:
                    if sub.tag == "Section":
                        _ca_node_records(sub, cur["items"])
    parts[0]["amend"] = _ca_notes(schedule)
    for n, part in enumerate(parts):
        records.append((f"part {n} title", part["title"]))
        records.append((f"part {n} trailing text", _ca_tokens(*part["trailing"])))
        records.append((f"part {n} amendment notes", part["amend"]))
        records += [(f"part {n} node", r) for r in part["items"]]
    return records


def _ca_served_schedule(annex):
    records = [("heading", _ca_tokens(annex.get("number"), annex.get("title")))]
    for n, part in enumerate(annex.get("parts", [])):
        records.append((f"part {n} title", _ca_tokens(part.get("title"))))
        records.append((f"part {n} trailing text", _ca_tokens(part.get("trailing_text"))))
        records.append((f"part {n} amendment notes", _ca_tokens(*[a.get("note") for a in part.get("amendments", [])])))
        nodes = []
        _ca_served_points(part.get("items", []), nodes)
        records += [(f"part {n} node", r) for r in nodes]
    return records


def _ca_source_tables(schedule):
    """[(header_rows, rows, n_spanning_cells, caption, title, footnotes)] for every CALS table of the
    schedule, cells as ordered words. A table's caption is the <Caption> of ITS <TableGroup> (it precedes
    the table), its footnotes the group's <Footnote>s after it."""
    out = []
    for tg in schedule.iter("TableGroup"):
        caption, tables = [], []
        for child in tg:
            if child.tag == "Caption":
                caption.append(_ca_source_text(child))
            elif child.tag == "table":
                header, body, spans, title = [], [], 0, ()
                for group in child:
                    if group.tag == "title":
                        title = _ca_tokens(_ca_source_text(group))
                    if group.tag != "tgroup":
                        continue
                    for section in group:
                        if section.tag not in ("thead", "tbody"):
                            continue
                        for row in section:
                            cells = [_ca_tokens(_ca_source_text(e)) for e in row]
                            spans += sum(1 for e in row if e.get("namest") or e.get("nameend") or e.get("morerows"))
                            (header if section.tag == "thead" else body).append(cells)
                tables.append([header, body, spans, _ca_tokens(*caption), title, []])
                caption = []
            elif child.tag == "Footnote" and tables:
                tables[-1][5].append(_ca_tokens(_ca_source_text(child)))
        out += [tuple(t) for t in tables]
    return out


def _ca_served_tables(annex):
    return [t for part in annex.get("parts", []) for t in part.get("tables", [])]


def _ca_check_tables(schedule, annex):
    """Every source table cell appears in the served structured table, in order, and its flattened row exists."""
    problems = []
    want, got = _ca_source_tables(schedule), _ca_served_tables(annex)
    if len(want) != len(got):
        return [f"{annex['label']}: {len(want)} tables in the source but {len(got)} served structured"]
    item_text = {}

    item_label = {}

    def collect(point):
        item_text[point["id"]] = _ca_tokens(point.get("text"))
        item_label[point["id"]] = point.get("label", "")
        for sub in point.get("sub_points", []):
            collect(sub)

    for part in annex.get("parts", []):
        for item in part.get("items", []):
            collect(item)
    for n, ((header, body, spans, caption, title, footnotes), table) in enumerate(zip(want, got), 1):
        if caption != _ca_tokens(table.get("caption")):
            problems.append(f"{annex['label']} table {n}: caption {table.get('caption')!r} is not the caption of its own "
                            f"table group in the source")
        if title != _ca_tokens(table.get("title")):
            problems.append(f"{annex['label']} table {n}: title differs from the source")
        if footnotes != [_ca_tokens(f) for f in table.get("footnotes", [])]:
            problems.append(f"{annex['label']} table {n}: footnotes differ from the source")
        served_header = [[_ca_tokens(c) for c in row] for row in table.get("header_rows", [])]
        served_body = [[_ca_tokens(c) for c in row] for row in table.get("rows", [])]
        for what, w, g in (("header rows", header, served_header), ("rows", body, served_body)):
            if w != g:
                at = next((i for i, (x, y) in enumerate(zip(w, g)) if x != y), min(len(w), len(g)))
                problems.append(f"{annex['label']} table {n}: {what} differ from the source at row {at} "
                                f"({len(w)} source rows, {len(g)} served)")
        if spans != len(table.get("spans", [])):
            problems.append(f"{annex['label']} table {n}: {spans} spanning cells in the source, "
                            f"{len(table.get('spans', []))} recorded")
        for ids, rows in ((table.get("header_row_ids", []), served_header), (table.get("row_ids", []), served_body)):
            if len(ids) != len(rows):
                problems.append(f"{annex['label']} table {n}: {len(rows)} rows but {len(ids)} flattened row ids")
                continue
            for rid, cells in zip(ids, rows):
                if item_text.get(rid) != _ca_tokens(*[" ".join(c) for c in cells]):
                    problems.append(f"{annex['label']} table {n}: flattened row {rid} does not match its cells")
        # a table with an "Item" column is cited by the printed item number, not by position
        headed = table.get("header_rows") and re.fullmatch(r"(?i)\s*(items?|no\.?|item no\.?)\s*",
                                                           table["header_rows"][-1][0] or "")
        if headed:
            for rid, cells in zip(table.get("row_ids", []), table.get("rows", [])):
                item = (cells[0] if cells else "").strip()
                if item and not item_label.get(rid, "").endswith(f"item {item}") and f"item {item} (" not in item_label.get(rid, ""):
                    problems.append(f"{annex['label']} table {n}: row {rid} is labelled {item_label.get(rid)!r}, "
                                    f"not by its printed item {item!r}")
    return problems


def _ca_expected_status(element, pit):
    start = element.get("{http://justice.gc.ca/lims}inforce-start-date") or ""
    if (start and pit and start > pit) or element.get("in-force") == "no":
        return "not_in_force"
    texts = [c for c in element if c.tag == "Text"]
    if texts and is_repealed_text(texts[0]):
        return "repealed"
    return ""


def label_duplicates(units, *, allow_split_containers=True):
    """Served labels that more than one unit carries, minus the cases where sharing is the design.

    `units`: dicts with `id`, `label`, `parent` (id or None), `numbered` (the unit has its own printed number)
    and `has_text`. A label is a citation, so two units answering to one is a unit a reader cannot name. Allowed,
    by category (each only where stated):

    - ``own_words``: a container and its ONE unnumbered child, which is the container's own words ("section 5"
      and its lead paragraph, a schedule and its single unnamed part, a quoted block and the block inside it).
      A second unnumbered child of the same container is not allowed: it is a duplicate.
    - ``split_container`` (when allowed): text-less containers that repeat one label because the source splits one provision's
      children between two blocks (Bank Act, quoted amendments of section 316): every child carries its own label.

    Returns [(label, [ids of the units that cannot be told apart])], in served order, empty if every label is
    unique or allowed.
    """
    units = list(units)
    by_label = {}
    for unit in units:
        by_label.setdefault(unit["label"], []).append(unit)
    children = {}
    for unit in units:
        children.setdefault(unit["parent"], []).append(unit)
    out = []
    for label, group in by_label.items():
        if len(group) < 2 or not label:
            continue
        ids = {u["id"] for u in group}
        allowed, claimed = set(), set()
        for unit in group:
            parent = unit["parent"]
            if parent in ids and not unit["numbered"] and parent not in claimed:
                claimed.add(parent)  # the parent's own words: one per parent
                allowed.add(unit["id"])
        rest = [u for u in group if u["id"] not in allowed]
        if allow_split_containers and len(rest) > 1 and all(not u["has_text"] and children.get(u["id"]) for u in rest):
            child_labels = [c["label"] for u in rest for c in children[u["id"]]]
            if len(child_labels) == len(set(child_labels)):
                continue  # split_container
        if len(rest) > 1:
            out.append((label, [u["id"] for u in rest]))
    return out


def _ca_walk_ids(data):
    for article in data["articles"]:
        yield article["id"]
        stack = list(article["paragraphs"])
        while stack:
            node = stack.pop(0)
            yield node["id"]
            stack = node.get("points", []) + node.get("sub_points", []) + stack
    for annex in data["annexes"]:
        yield annex["id"]
        stack = [i for part in annex["parts"] for i in part["items"]]
        while stack:
            node = stack.pop(0)
            yield node["id"]
            stack = node.get("sub_points", []) + stack
    for heading in data["headings"]:
        yield heading["id"]


def _ca_label_units(data):
    """Every served node of a Canadian document as a `label_duplicates` unit."""
    def unit(node, parent):
        return {"id": node["id"], "label": node.get("label", ""), "parent": parent,
                "numbered": bool(node.get("number") or node.get("key")), "has_text": bool(node.get("text"))}

    def below(node, parent):
        for child in node.get("points", []) + node.get("sub_points", []):
            yield unit(child, parent)
            yield from below(child, child["id"])

    for article in data["articles"]:
        yield unit(article, None)
        for paragraph in article["paragraphs"]:
            yield unit(paragraph, article["id"])
            yield from below(paragraph, paragraph["id"])
    for annex in data["annexes"]:
        yield unit(annex, None)
        for part in annex["parts"]:
            part_id = part.get("id") or annex["id"] + "-part-" + str(annex["parts"].index(part))
            yield {"id": part_id, "label": part.get("label", ""), "parent": annex["id"], "numbered": False,
                   "has_text": False}
            for item in part["items"]:
                yield unit(item, part_id)
                yield from below(item, item["id"])


def check_ca_document(root, data) -> list[str]:
    """Problems found comparing a parsed Canadian document with its source tree.
    Empty means "no dropped, invented or moved words per node, unique non-empty
    ids, every definition non-empty, statuses agree with the source" within
    the limits stated above; it does not mean "identical to the source"."""
    problems = []
    pit = root.get("{http://justice.gc.ca/lims}pit-date") or ""
    body = root.find("Body")
    sections = [c for c in body if c.tag == "Section"] if body is not None else []
    headings = [c for c in body if c.tag == "Heading"] if body is not None else []
    schedules = [c for c in root if c.tag == "Schedule"]

    if len(sections) != len(data["articles"]):
        problems.append(f"{len(sections)} sections in the source but {len(data['articles'])} articles served")
    if len(schedules) != len(data["annexes"]):
        problems.append(f"{len(schedules)} schedules in the source but {len(data['annexes'])} annexes served")
    if len(headings) != len(data["headings"]):
        problems.append(f"{len(headings)} headings in the source but {len(data['headings'])} served")

    for label, shared in label_duplicates(_ca_label_units(data))[:5]:
        problems.append(f"served label {label!r} is carried by {len(shared)} units that cannot be told apart "
                        f"({shared[:3]}): a label is a citation and must be unique within the document")

    ids = list(_ca_walk_ids(data))
    blank = [i for i in ids if not i]
    if blank:
        problems.append(f"{len(blank)} served node(s) have an empty id")
    repeated = sorted({i for i in ids if ids.count(i) > 1}) if len(set(ids)) != len(ids) else []
    if repeated:
        problems.append(f"duplicate ids: {repeated[:5]}")

    served_ids = set(ids)
    for definition in data["definitions"]:
        if not definition["text"].strip():
            problems.append(f"definition {definition['term']!r} has no text")
        if not definition["term"].strip():
            problems.append(f"definition at {definition['citation_id']} has no term")
        if definition["citation_id"] not in served_ids:
            problems.append(f"definition {definition['term']!r} points at missing id {definition['citation_id']}")
    body_definitions = [d for s in sections for d in _ca_body_definitions(s, [])]
    if len(body_definitions) != len(data["definitions"]):
        problems.append(
            f"{len(body_definitions)} definition sites in the body but {len(data['definitions'])} glossary entries"
        )

    repealed_sites = sum(
        1 for d in body_definitions
        if is_repealed_text(d if d.tag == "Text" else next((t for t in d if t.tag == "Text"), d))
    )
    served_repealed = sum(1 for d in data["definitions"] if d.get("status") == "repealed")
    if repealed_sites != served_repealed or any(d.get("status", "") not in ("", "repealed") for d in data["definitions"]):
        problems.append(f"{repealed_sites} repealed definition sites in the body but {served_repealed} glossary entries "
                        f"marked repealed")

    expected = [_ca_expected_status(s, pit) for s in sections]
    served = [a.get("status", "") for a in data["articles"]]
    if expected != served[: len(expected)] or len(expected) != len(served):
        bad = [a["label"] for e, a in zip(expected, data["articles"]) if e != a.get("status", "")]
        problems.append(f"status differs from the source on {len(bad)} article(s): {bad[:3]}")

    for article in data["articles"]:
        stale = [p["id"] for p in article["paragraphs"]
                 if not p.get("number") and p["id"].startswith(article["id"] + "-text")
                 and p.get("status", "") != article.get("status", "")]
        if stale:
            problems.append(f"{article['label']}: lead paragraph(s) {stale[:2]} do not carry the section's status "
                            f"{article.get('status')!r}")

    for section, article in zip(sections, data["articles"]):
        want, got = _ca_source_records(section), _ca_served_records(article)
        if want != got:
            at = next((n for n, (w, g) in enumerate(zip(want, got)) if w != g), min(len(want), len(got)))
            problems.append(
                f"{article['label']}: text differs from the source at node {at} "
                f"({len(want)} source nodes, {len(got)} served)"
            )

    for heading, served_heading in zip(headings, data["headings"]):
        words = [served_heading.get("label"), served_heading.get("title")]
        words += [a.get("note") for a in served_heading.get("amendments", [])]
        if _ca_tokens(_ca_source_text(heading)) != _ca_tokens(*words):
            problems.append(f"heading {served_heading.get('title')!r}: text differs from the source")

    for schedule, annex in zip(schedules, data["annexes"]):
        want, got = _ca_source_schedule(schedule), _ca_served_schedule(annex)
        if want != got:
            at = next((n for n, (w, g) in enumerate(zip(want, got)) if w != g), min(len(want), len(got)))
            where = (want[at] if at < len(want) else got[at])[0]
            problems.append(
                f"{annex['label']}: words differ from the source schedule at record {at} ({where}; "
                f"{len(want)} source records, {len(got)} served)"
            )
        problems += _ca_check_tables(schedule, annex)
    if sum(1 for _ in root.iter("table")) != sum(len(_ca_served_tables(a)) for a in data["annexes"]):
        problems.append("tables in the source and structured tables served differ in number")

    prelim_source = [
        _ca_source_text(c) for c in root if c.tag in ("Introduction", "Order")
    ]
    if _ca_tokens(*prelim_source) != _ca_tokens(*[p["text"] for p in data["preliminary"]]):
        problems.append("preliminary text (introduction/order) differs from the source")

    meta = data["document"]
    ident = root.find("Identification")
    if ident is not None:
        note = ident.find("ReaderNote")
        if note is not None and _ca_tokens(_ca_source_text(note)) != _ca_tokens(meta.get("reader_note")):
            problems.append("reader's note differs from the source")
    if not meta.get("title"):
        problems.append("document has no title")
    if meta.get("language") != "en":
        problems.append(f"document.language is {meta.get('language')!r}, not 'en'")
    recent = [a for a in root.iter("Amendment") if a.find("AmendmentCitation") is not None]
    if len(recent) != len(meta.get("recent_amendments", [])):
        problems.append("recent amendments do not match the source")
    return problems


def _ca_has_term(element) -> bool:
    return element.find(".//DefinedTermEn") is not None


def _ca_body_definitions(node, out):
    """Definition sites of this instrument's own terms (not inside quoted amending text): every
    <Definition> element, plus every <Text> that defines a term inline outside one ("In this Act,
    X means ..."), except the lead <Text> of a <Definition> that has no term of its own, which that
    <Definition> already accounts for."""
    children = list(node)
    for n, child in enumerate(children):
        if child.tag == "AmendedText":
            continue
        if child.tag == "Definition":
            out.append(child)
        elif child.tag == "Text" and node.tag != "Definition" and inline_terms(child):
            following = children[n + 1] if n + 1 < len(children) else None
            termless = (
                following is not None and following.tag == "Definition"
                and not any(_ca_has_term(t) for t in following if t.tag == "Text")
            )
            if not termless:
                out.append(child)
        _ca_body_definitions(child, out)
    return out


# --- Guidance (narrative PDFs) ----------------------------------------------
#
# EBA Guidelines and (later) consultation papers have no structure in the
# source: the "tree" is typography, derived by common/narrative.py. There is
# no declared total to reconcile against (UK's NumberOfProvisions) and no
# third party's artifact to diff against (Sweden's lagen.nu). So this is
# built from the two things that CAN be checked mechanically, and it ships
# with the parser because a parser without its gate would let that loss through.

GUIDANCE_EXCLUSION_KINDS = frozenset(
    {"header_lines", "page_number_lines", "footnote_lines", "footnote_markers", "word_repairs", "decoration_lines",
     "table_header_rows", "closing_blocks", "amendment_markers",
     "margin_note_lines", "page_note_lines", "footnote_rules", "heading_overprints", "line_splits", "figure_lines",
     "repeated_box_headers"}
)


def _canon(text: str) -> str:
    """Whitespace-free form. Whitespace is the one thing the extraction
    legitimately normalises (line wraps, " ," -> ","), so it is the one thing
    the comparison ignores — which also means a lost or added SPACE is
    invisible here."""
    return re.sub(r"\s+", "", text)


def _alnum(text: str) -> str:
    return re.sub(r"[\W_]+", "", text)


def _walk_nodes(node):
    yield node
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        yield from _walk_nodes(child)


def _guidance_units(articles):
    """Every served text chunk, in reading order: (where, text)."""
    for a in articles:
        heading = f"{a.get('number') or ''} {a.get('title') or ''}".strip()
        yield f"article {a.get('id')} heading", heading
        for p in a.get("paragraphs") or []:
            yield f"paragraph {p.get('id')}", p.get("text") or ""
            yield from _guidance_points(p.get("points") or [])
            if p.get("trailing_text"):
                yield f"paragraph {p.get('id')} trailing_text", p["trailing_text"]


def _guidance_points(points):
    for pt in points:
        yield f"point {pt.get('id')}", pt.get("text") or ""
        yield from _guidance_points(pt.get("sub_points") or [])
        if pt.get("trailing_text"):
            yield f"point {pt.get('id')} trailing_text", pt["trailing_text"]


def _heading_nouns(scheme) -> dict[str, str]:
    """Article `type` -> the noun its label uses, as the scheme declares them
    ("section", and "Title" for a rule that names one)."""
    nouns = {scheme.section_noun.lower(): scheme.section_noun}
    nouns.update({r.noun.lower(): r.noun for r in scheme.headings if r.noun})
    return nouns


def _restart_types(scheme) -> set[str]:
    """Article types whose heading restarts numbering (an Annex)."""
    return {r.noun.lower() for r in scheme.headings if r.restart and r.noun}


def _guidance_positions(articles, scheme, narrative, row_ids=frozenset()):
    """(node, id, label) for every article, paragraph and point, in reading
    order, where id and label are what the node's POSITION in the tree
    implies: the source's own article at that position (re-derived from the
    body, not read from the output), the restart heading it sits under, and
    each node's parent chain plus own printed marker. Never read from the
    node's own id/label fields, which a mutation can leave pointing at the old place.

    `row_ids` are the ids of the table-row paragraphs the BODY yields (not the
    output's claim): a served paragraph with one of those ids is the k-th row
    of its article. Further paragraphs in a row are numbered within it.
    """
    unnumbered = 0

    def _alabel(a):
        n = a.get("number") or ""
        return (f"{_heading_nouns(scheme).get(a.get('type'), scheme.section_noun)} {n}" if n else (a.get("title") or ""))

    # an article label that repeats (an unnumbered heading set under every guideline) gives its unnumbered
    # paragraphs no unique label by itself: those say which numbered paragraph they follow
    repeated = ({lab for lab, c in Counter(_alabel(a) for a in articles if a.get("paragraphs")).items() if c > 1}
                if scheme.closing_blocks else set())
    source = narrative.articles
    ptr = 0
    for k, a in enumerate(articles):
        # A served article is matched to the source article it CLAIMS to be, looking only forward, so one
        # that was removed shows up as missing (and the ones after it keep their own positions) instead of
        # shifting every later article onto the wrong source. An id that matches nothing falls back to the
        # next source article in order, and then the id and label comparison fails the node.
        # The source articles the scan steps over are NOT forgotten here: the source's marker trace is
        # compared with the served one below ("served markers differ"), which names each as missing
        # (sources/eba/tests/test_article_matching.py removes, duplicates, reorders and renames articles).
        j = next((x for x in range(ptr, len(source)) if source[x].id == a.get("id")), None)
        if j is None:
            j = ptr
        src = source[j] if j < len(source) else None
        ptr = j + 1
        aid = src.id if src else f"s?{k}"
        alabel = src.label if src else ""
        yield a, aid, alabel
        rows = 0
        row_paragraph = 0
        continuations = {p.id for p in src.paragraphs if re.search(r"\.r\d+\.u\d+$", p.id)} if src else set()
        unnumbered_here = 0
        last_numbered = ""
        restart = narrative.article_restart.get(aid)
        for p in a.get("paragraphs") or []:
            pnum = p.get("number") or ""
            if pnum and restart:
                ns = restart_ns(*restart)
                pid, plabel = f"{ns}.p{pnum}", f"{restart_prefix(*restart)}{scheme.noun} {pnum}"
            elif pnum:
                pid, plabel = f"p{pnum}", f"{scheme.noun} {pnum}"
                last_numbered = pnum
            elif p.get("id") in row_ids:
                rows += 1
                row_paragraph = 1
                pid, plabel = f"{aid}.r{rows}", f"{alabel}, row {rows}"
            elif p.get("id") in continuations:
                row_paragraph += 1
                pid, plabel = f"{aid}.r{rows}.u{row_paragraph}", f"{alabel}, row {rows}, paragraph {row_paragraph}"
                # deliberate mirror of narrative._disambiguate_unnumbered's suffix for these labels
                if alabel in repeated and last_numbered:
                    plabel += f" (after {scheme.noun} {last_numbered})"
            else:
                unnumbered += 1
                unnumbered_here += 1
                pid = f"{aid}.u{live_position(unnumbered, scheme.retired_unnumbered)}"
                # a `closing_blocks` document numbers them per article, so labels (and their bullets') are unique
                plabel = (f"{alabel} (unnumbered paragraph {unnumbered_here}"
                          f"{' after ' + scheme.noun + ' ' + last_numbered if alabel in repeated and last_numbered else ''})"
                          if scheme.closing_blocks else f"{alabel} (unnumbered paragraph)")
            yield p, pid, plabel
            yield from _guidance_point_positions(p.get("points") or [], pid, plabel, scheme)


def _guidance_point_positions(points, parent_id, parent_label, scheme):
    for pt in points:
        pid = f"{parent_id}.{pt.get('key')}"
        plabel = f"{parent_label}{point_label(scheme, pt.get('key'))}"
        yield pt, pid, plabel
        yield from _guidance_point_positions(pt.get("sub_points") or [], pid, plabel, scheme)


def _figure_unit_text(node: dict) -> str:
    parts = [node.get("text", ""), node.get("trailing_text", "")]
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        parts.append(_figure_unit_text(child))
    return " ".join(" ".join(parts).split())


def _guidance_figure_problems(body, articles, layout) -> list[str]:
    """The diagrams a layout declares (`Figure`): their text is counted as removed, the caption is still served, the
    paragraph that holds it carries one `figures` entry that says what was left out and where to see it, and the
    description in that entry (our words, not the publisher's) is nowhere in a served text."""
    figures = tuple(getattr(layout, "figures", ()) or ())
    problems: list[str] = []
    entries: list[tuple[str, dict]] = []
    stray = []
    for a in articles:
        for entry in a.get("figures") or []:
            entries.append((a.get("id"), entry))
        for p in a.get("paragraphs") or []:
            for node in _walk_nodes(p):
                if node.get("figures") and node is not p:
                    stray.append(node.get("id"))
            for entry in p.get("figures") or []:
                entries.append((p.get("id"), entry))
    if stray:
        problems.append(f"a figures entry sits on {stray}: only a numbered paragraph, or the article whose heading is the "
                        f"caption, carries one")
    for f in figures:
        if not layout.first_page <= f.page <= layout.last_page:
            problems.append(f"figure on p{f.page} is outside the pages the layout serves ({layout.first_page}-{layout.last_page})")
    removed = sum(1 for f in figures if f.area is not None)
    declared = sum(f.lines for f in figures if f.area is not None)
    got = body.exclusions.get("figure_lines")
    if removed and got != declared:
        problems.append(f"figure_lines: removed {got}, the layout declares {declared}")
    if not removed and got:
        problems.append(f"figure_lines: removed {got} but the layout declares no figure area")
    matched: set[int] = set()
    texts = [_figure_unit_text(p) for a in articles for p in a.get("paragraphs") or []] + \
            [" ".join((a.get("title") or "").split()) for a in articles] + \
            [" ".join(t.split()) for t in body.footnotes.values()]
    for fig in figures:
        key = " ".join((getattr(fig, "anchor", None) or fig.caption).split())
        what = f"figure on p{fig.page} ({key[:50]!r})"
        holders = [p for a in articles for p in a.get("paragraphs") or [] if key in _figure_unit_text(p)] or \
                  [(a.get("paragraphs") or [a])[0] for a in articles if key in " ".join((a.get("title") or "").split())]
        if not holders:
            problems.append(f"{what}: its caption is not found in any served paragraph or heading")
        elif len(holders) > 1:
            problems.append(f"{what}: its caption is found in {len(holders)} paragraphs, so the figure cannot be placed")
        same = [(i, e) for i, (pid, e) in enumerate(entries) if e.get("description") == fig.description]
        if holders and len(holders) == 1 and len(same) != 1:
            problems.append(f"{what}: {len(same)} figures entries carry its description, expected exactly 1")
        for i, e in same:
            matched.add(i)
            if holders and entries[i][0] != holders[0].get("id"):
                problems.append(f"{what}: its entry is on {entries[i][0]}, the caption is in {holders[0].get('id')}")
            if e.get("reproduced") is not False or e.get("caption") != fig.caption or e.get("pdf_page") != fig.page \
                    or not str(e.get("note", "")).startswith("Diagram not reproduced") \
                    or not str(e.get("source_url", "")).endswith(f"#page={fig.page}"):
                problems.append(f"{what}: its entry does not carry the declared caption, page and description, the not-reproduced note and the PDF page link")
        desc = " ".join(fig.description.split())
        if any(desc in t or " ".join(desc.split()[:8]) in t for t in texts):
            problems.append(f"{what}: its description is served in a text, where it would read as the publisher's words")
    for i, (pid, e) in enumerate(entries):
        if i not in matched:
            problems.append(f"{pid}: a figures entry for p{e.get('pdf_page')} that the layout does not declare")
    return problems


def check_guidance_document(body, data, scheme, layout=None, expected_paragraphs=None) -> list[str]:
    """Fidelity check for a narrative-PDF guidance document.

    `body` is the `common.narrative_pdf.NarrativeBody` the parse was made
    from, `data` the dict that will be written (`{"articles": [...],
    "extraction": {...}}`), `scheme` the NumberingScheme, and `layout` the
    PdfLayout (optional; enables the furniture-count check). With
    `expected_paragraphs` (the registry's pinned count of numbered paragraphs)
    a different count fails here, not only in ingest. Empty list == clean,
    within what this looks for.

    WHAT IT CHECKS
      1. Numbering continuity: paragraph numbers run on from the first
         number within each scope with no gap, repeat or reordering; every
         point list is a prefix of a declared sequence (a, b, c ... / i, ii,
         iii ...), so a dropped or duplicated marker breaks it.
      2. Two-way containment against the extracted body. The served units
         are laid against the body text in reading order. (a) Each unit must
         be found in the body at or after the end of the previous one: an
         invented, altered or mis-ordered word, or a duplicated unit, is not
         found. (b) What lies BETWEEN consecutive units in the body must be
         fully explained: nothing but one paragraph/point marker and the
         document's headings. Anything else is text the parse dropped.
      2b. Boundaries and completeness: no served text contains the marker
         the splitter would have accepted NEXT at that point (the following
         paragraph number, a point's next sibling, the first item of a
         list), and the sequence of article/paragraph/point
         ids equals the one the source's markers produce (same ids, same
         order, same parents). The served ids are derived from each node's
         position in the tree, and every node's own id and label must equal
         what that position implies.
      3. Named, counted exclusions: what extraction removed (running
         headers, page numbers, footnote text and markers) and every word
         repair is recorded in `data["extraction"]` and must equal what the
         extractor counted; with `layout`, one header and one page number per
         page.

    WHAT A CLEAN RUN DOES NOT PROVE — read this before trusting it.
      - Both sides come from the same pypdf extraction. If pypdf drops or
        scrambles text from the PDF, body and units agree on the error. An
        independent count (PDF tag tree, translation) is the cure; see the
        PR notes for the spike.
      - Whitespace is ignored on both sides: a lost or added space, or two
        words wrongly glued, is invisible. Word repairs (rejoining "a r
        emote") are trusted transformations: they are listed in
        `extraction.word_repairs` and pinned by the tests, not re-derived.
      - A dropped run that is exactly one marker-shaped token ("a)", "14.")
        sitting between two units passes the gap check; the marker trace (2b)
        and continuity (1) are what catch it.
      - The marker trace re-runs the SPLITTER's rules over the body, so if a
        rule is wrong the same way on both sides (a marker the splitter
        never recognises, a paragraph it wrongly accepts) the two agree. The
        boundary scan (2b-i) is the independent half: it catches an
        unrecognised marker only when the token is still visible, in marker
        form, in a unit's text.
      - A line that OPENS like a marker and was not accepted as one (a
        numbering jump, a misread "54." printed as "55.") fails the gate
        unless the scheme declares it prose (`prose_line_starts`); this is the
        check that catches a final paragraph folded into the one before, which
        the id trace, built by the same splitter, repeats. The registry's
        pinned paragraph count is checked here too. Neither real guideline has
        such a line.
      - The in-text boundary scan flags only the marker that WOULD be next, so
        sentence-final cross-references ("... in paragraph 54.", "30 September
        2019.") are prose, not boundaries. The price: a merge that swallows a
        marker which is not next ("5" absorbing "7." with 6 served) is caught
        by the id trace and continuity, not by the scan. This replaced a scan
        that flagged every marker-shaped token, which EBA/GL/2019/02's
        cross-references and dates made unusable.
      - A node that carries a QUOTATION (an amending guideline quotes the text it
        inserts, with its own lists and numbering) is not scanned for marker-shaped
        tokens: they belong to the quoted document. The quote's extent is declared by
        the scheme, and an unclosed one raises in the splitter.
      - Hyphens and the spacing of a word cannot be read off this gate (both
        sides share pypdf's spacing, and whitespace is ignored). EBA/GL/2019/02's
        "sub - contractors", "up - to-date" (EBA/GL/2022/15) and a kerning
        split no heuristic proposed were found only by the poppler comparison,
        scripts/diff_guidance_vs_poppler.py: run it for every new guideline.
      - Each article's heading is matched to the printed heading the splitter
        derived it from (by body line, `Narrative.article_heading` and
        `heading_spans`), not searched for by text, which finds
        "Subject matter" inside "2. Subject matter, scope and definitions".
      - A merge that strips the marker token as well as joining the texts
        (so the unit reads as one sentence) still changes the id trace, so
        it is caught there; what is not caught is two units that are
        genuinely one in the source but were split by the printed layout.
      - Ancestor headings (chapter and section titles above the lowest
        heading) are not served as nodes. The list is re-derived from the
        body and must equal the output's copy, but their text is not served
        and their loss from the output would not be seen.
      - EBA tables are flattened to running text by the extractor (the para 8
        glossary entry is "Biometric data Personal data relating to ...");
        no row/column structure exists to check. A layout that declares
        `tables="tagged"` (ESMA) gets one served unit per row of the PDF's own
        structure tree, cells joined by " | ": the gate checks the units are
        exactly the rows the body yields (a merged or split row fails), that the
        tree's rows agree with rows re-derived from text positions alone, and that
        each declared table is term | text. Cell order and row order are
        read from the tree and then checked against the page (cells left to
        right, rows top to bottom); a tree wrong in a way the page does not show
        (two cells swapped in a row whose text cannot be told apart by position,
        which no real table has) passes. A layout that declares its tables
        gapless (`table_rows_gapless`: rows set line after line, no extra space) gives
        up the row COUNT check by position: each row must start level and the order is
        checked, and the layout's `table_row_counts`, read off the PDF by eye, is what
        notices a row merged or split in the tree. A PDF with no structure
        tree has no tables at all (the layout fails loudly).
      - Headings of a positional layout are cross-checked against the PDF's
        typography: the lines printed entirely in a bold or italic face must be
        exactly the headings the scheme found. An emphasised line that is not a
        heading (a bold run-in alone on a line) fails until the scheme says so.
      - Text moved across the point / trailing_text boundary is invisible:
        units are compared as one reading-order sequence, so a sentence
        shifted from the end of a point into the paragraph's or point's
        `trailing_text` (or back) still sits in the right place. The
        splitter never sets `trailing_text` (text after a list is appended
        to the last point), so this cannot arise from the parse today.
        MUST FIX before any consultation-paper adapter, whose text does
        close after lists: the splitter must emit trailing_text and the
        gate must check which field text lives in.
      - Text in the PDF outside the declared body region is out of scope by
        declaration, not proved absent.
    """
    problems: list[str] = []
    articles = data.get("articles") or []
    extraction = data.get("extraction") or {}
    # re-derived from the body, never from the output
    narrative = split(body, scheme)

    # --- 1. continuity and ids -------------------------------------------
    para_rx = re.compile(scheme.paragraph)
    last: dict[str, int] = {}
    last_sfx: dict[str, str] = {}
    ids: dict[str, int] = {}
    unnumbered = 0

    def note_id(node_id, where):
        if not node_id:
            problems.append(f"{where}: empty id")
        ids[node_id] = ids.get(node_id, 0) + 1

    def check_points(points, owner):
        keys = [p.get("key") for p in points]
        if keys and not any(keys == sequence(r.sequence, len(keys)) for r in scheme.points):
            problems.append(f"{owner}: point keys {keys} are not an unbroken run of any declared sequence")
        for pt in points:
            note_id(pt.get("id"), f"point under {owner}")
            if not (pt.get("text") or "").strip():
                problems.append(f"point {pt.get('id')}: empty text")
            if not pt.get("label"):
                problems.append(f"point {pt.get('id')}: empty label")
            check_points(pt.get("sub_points") or [], f"point {pt.get('id')}")

    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) + "|" if info else "|"
        note_id(a.get("id"), "article")
        if not a.get("label"):
            problems.append(f"article {a.get('id')}: empty label")
        for p in a.get("paragraphs") or []:
            note_id(p.get("id"), f"paragraph in {a.get('id')}")
            if not (p.get("text") or "").strip():
                problems.append(f"paragraph {p.get('id')}: empty text")
            if not p.get("label"):
                problems.append(f"paragraph {p.get('id')}: empty label")
            number = p.get("number") or ""
            if number:
                # the marker may or may not carry trailing punctuation ("14." vs "3.10")
                m = next(
                    (mm for cand in (number, number + ".")
                     if (mm := para_rx.fullmatch(cand)) and mm.group("number") == number),
                    None,
                )
                if not m:
                    problems.append(f"paragraph {p.get('id')}: number {number!r} does not fit the scheme")
                else:
                    scope = ns + (m.groupdict().get("scope") or "")
                    n = int(m.group("n"))
                    leading = number in getattr(scheme, "leading_numbers", ()) and scope not in last
                    sfx = m.groupdict().get("sfx") or ""
                    want = last.get(scope, scheme.first_number - 1) + 1  # (a declared leading number is outside the count)
                    prefix = number[: m.start("n") - m.start("number")]
                    while f"{prefix}{want}" in getattr(scheme, "skipped_numbers", ()):
                        want += 1
                    if leading:
                        pass  # declared: printed before the scope's first number, outside the count
                    elif sfx:
                        if n != last.get(scope) or sfx != next_suffix(last_sfx.get(scope, "")):
                            problems.append(
                                f"paragraph numbering: {number} is not the next insertion after "
                                f"{last.get(scope)}{last_sfx.get(scope, '')} at {p.get('id')}"
                                + (f" (scope {scope!r})" if scope else "")
                            )
                    elif n != want and (last.get(scope, scheme.first_number - 1), n) not in scheme.jumps:
                        problems.append(
                            f"paragraph numbering: expected {want}, got {n} at {p.get('id')}"
                            + (f" (scope {scope!r})" if scope else "")
                        )
                    if not leading:
                        last[scope] = n
                        last_sfx[scope] = sfx
            else:
                unnumbered += 1
            check_points(p.get("points") or [], f"paragraph {p.get('id')}")
    for node_id, count in ids.items():
        if count > 1:
            problems.append(f"id {node_id!r} appears {count} times")

    # --- 2. two-way containment ------------------------------------------
    # The heading list explains away body text in the gap check, so it must
    # not be taken from the output: a forged entry equal to a dropped sentence
    # would hide the loss. It is re-derived from the body and the output's
    # copy must equal it.
    headings = narrative.headings
    for (first, last), printed in zip(narrative.heading_spans, narrative.headings):
        if scheme.max_heading_lines is not None and last - first + 1 > scheme.max_heading_lines:
            problems.append(f"heading {printed[:60]!r} runs over {last - first + 1} lines (more than "
                            f"{scheme.max_heading_lines}): text glued onto a heading?")
    if (extraction.get("headings") or []) != headings:
        problems.append("extraction.headings differ from the headings the body yields")
    # headings a rule declares a count for: the count read must equal the declaration, and the output must say so
    declared = [(r, n) for r, n in zip(scheme.headings, getattr(narrative, "rule_hits", [])) if r.expected is not None]
    for rule, read in declared:
        if read != rule.expected:
            problems.append(f"heading rule {rule.noun or rule.pattern!r} declares {rule.expected} headings but read {read}")
    recorded_decl = extraction.get("declared_headings")
    want_decl = [{"rule": r.noun or r.pattern, "expected": r.expected, "read": n} for r, n in declared]
    if (recorded_decl or []) != want_decl:
        problems.append(f"extraction.declared_headings {recorded_decl} differ from the declared headings {want_decl}")
    body_canon = _canon(body.text)
    heading_canons = [_canon(h) for h in headings]
    title_canons = [_canon(t) for t in narrative.title_lines]
    # Longest first: a short heading ("Subject matter") is a substring of a
    # longer one ("2. Subject matter, scope and definitions"), and removing the
    # short one first would eat the middle of the long one.
    heading_by_length = sorted({hc for hc in heading_canons if hc}, key=len, reverse=True)
    marker_rxs = [re.compile(scheme.paragraph)] + [re.compile(r.pattern) for r in scheme.points]

    def explained(gap: str, start: bool = False) -> bool:
        if start:  # the document's title lines, at the very start only
            for tc in title_canons:
                if gap.startswith(tc):
                    gap = gap[len(tc):]
        for hc in heading_by_length:
            if hc in gap:
                gap = gap.replace(hc, "", 1)
        return gap == "" or any(rx.fullmatch(gap) for rx in marker_rxs)

    line_offsets = [0]
    for body_line in body.lines:
        line_offsets.append(line_offsets[-1] + len(_canon(body_line)))
    cursor = 0
    line_start_rules = [re.compile(r.pattern) for r in scheme.points if r.line_start_only]
    block_start_lines = set(getattr(body, "block_starts", ()))
    for where, text in _guidance_units(articles):
        c = _canon(text)
        if not c:
            continue
        if where.endswith("heading"):
            # A served heading is "number title"; the source prints it with
            # more ("Title V – Guidelines ...", "Chapter 1 First"). The
            # splitter knows which printed heading each article is the lowest
            # of, and on which body lines it sits (derived above from the body
            # itself, not read from the output), so it is looked up, not
            # searched for. The served words must be the tail of the printed
            # heading once punctuation is ignored.
            aid = where[len("article "):-len(" heading")]
            hidx = narrative.article_heading.get(aid)
            if hidx is None or hidx >= len(heading_canons):
                problems.append(f"{where}: no printed heading in the body corresponds to this article")
                continue
            # exact, punctuation included (whitespace was normalised by the
            # splitter): "third-party" must not pass as "thirdparty"
            art = next((x for x in articles if f"article {x.get('id')} heading" == where), {})
            if (art.get("number") or "", art.get("title") or "") != tuple(narrative.heading_parts[hidx]):
                problems.append(
                    f"{where}: served heading {text[:70]!r} is not the printed heading {headings[hidx][:70]!r}"
                )
                continue
            start_line, end_line = narrative.heading_spans[hidx]
            pos = line_offsets[start_line]
            c = body_canon[pos:line_offsets[end_line + 1]]
        else:
            pos = body_canon.find(c, cursor)
        if pos < cursor or pos < 0:
            problems.append(
                f"{where}: text not found in the body at or after the previous unit "
                f"(invented, altered, duplicated or out of order): {text[:70]!r}"
            )
            continue
        if not where.endswith("heading"):
            # Spacing. Everything above compares with whitespace removed, so a
            # word cut in two ("account able") or two glued ("ofthe") by anything
            # after extraction passes. The unit's text must be, character for
            # character, a stretch of the body lines it came from, joined and
            # tidied the way the splitter joins them.
            first_line = min(bisect_right(line_offsets, pos) - 1, len(body.lines) - 1)
            last_line = min(bisect_right(line_offsets, pos + len(c) - 1) - 1, len(body.lines) - 1)
            # A marker printed only at a line start also runs inline in text, so the scan for
            # marker-shaped tokens skips such a rule; its position is judged here instead: a line
            # of this unit's own stretch of the body, after its first, that opens with the marker
            # is another unit's start that was merged in.
            for k in range(first_line + 1, last_line + 1):
                head = body.lines[k].split()[:1]
                if (head and any(rx_.fullmatch(head[0]) for rx_ in line_start_rules)
                        and not any(body.lines[k].startswith(pr) for pr in scheme.prose_line_starts)):
                    problems.append(
                        f"{where}: body line {k} starts with the marker {head[0]!r} inside this unit's text "
                        f"(a point merged into it?)"
                    )
                    break
            # One unit, one source block: a unit must not run across the start of a block that begins back
            # at the paragraph indent after a list: that text is a closing paragraph, not part of this unit.
            crossed = [k for k in range(first_line + 1, last_line + 1) if k in block_start_lines]
            if crossed:
                problems.append(
                    f"{where}: runs across the start of a closing block at body line {crossed[0]} "
                    f"({body.lines[crossed[0]][:40]!r}): two source blocks in one unit"
                )
            window = join_pieces(scheme, body.lines[first_line:last_line + 1])
            if " ".join(text.split()) not in window:
                problems.append(
                    f"{where}: the spacing of the served text is not the body's "
                    f"(a word split or glued after extraction?): {text[:70]!r}"
                )
        gap = body_canon[cursor:pos]
        if not explained(gap, start=cursor == 0):
            problems.append(f"body text not served before {where}: {gap[:90]!r}")
        cursor = pos + len(c)
    if not explained(body_canon[cursor:]):
        problems.append(f"body text not served after the last unit: {body_canon[cursor:][:90]!r}")

    # --- 2b. boundaries and completeness ---------------------------------
    # Containment cannot see where one unit ends and the next begins: fold
    # point (e) into (d) with " e) " left in the text and every word is still
    # present, in order. Two checks close that, both built from the marker
    # rules the splitter itself uses.
    #  (i) No served text may contain a marker-shaped token. The splitter
    #      splits at line starts; a unit's text is its lines joined, so a
    #      token that matches a marker rule anywhere inside it is a split the
    #      parse missed (or a unit merged afterwards).
    #  (ii) The markers the source prints, in order, are re-derived from the
    #      body (same scheme, same continuity and sequence rules) and must
    #      equal, id for id and in order, what is served: a missing final
    #      paragraph, a point under the wrong parent, a lost heading.
    para_cmp = re.compile(scheme.paragraph)
    point_cmp = [(r, re.compile(r.pattern)) for r in scheme.points]

    def scan(where, text, next_para, own_key, node_id=None):
        """Flag a token that is the marker the splitter would have accepted
        NEXT here: the following paragraph number, a point's next sibling, or
        the first item of a list. A token that merely LOOKS like a marker is
        prose and is let through: "... in paragraph 54.", "30 September
        2019.", "Section 8." end sentences and are not boundaries.

        `scheme.scan_ignore` (regex, reason) pairs blank declared contexts first."""
        for rx, _reason in getattr(scheme, "scan_ignore", ()):
            text = re.sub(rx, lambda mm: " " * len(mm.group(0)), text)
        tokens = text.split()
        quoted = narrative.quoted.get(node_id)
        if quoted:
            # a quotation carries another document's markers: take exactly its tokens out and still
            # scan the rest (the lead-in), where a real marker glued in must be found
            q = quoted.split()
            at = next((i for i in range(len(tokens) - len(q) + 1) if tokens[i:i + len(q)] == q), -1)
            if at < 0:
                problems.append(f"{where}: its quoted text is not in the text served (altered?)")
                return
            tokens = tokens[:at] + tokens[at + len(q):]
        # the lead-in of a quotation says "point a) is replaced": point keys are references there,
        # so only a PARAGRAPH marker (the next number) is judged in it
        point_rules_here = [] if quoted else point_cmp
        for tok in tokens:
            m = para_cmp.fullmatch(tok)
            if (m and next_para is not None and int(m.group("n")) == next_para
                    and (m.groupdict().get("scope") or "") == cur_scope[0]):
                problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                continue
            for rule, rx in point_rules_here:
                m = rx.fullmatch(tok)
                if not m:
                    continue
                if rule.line_start_only:
                    continue  # judged by position, against the body's lines, where the unit is located
                if rule.sequence == "bullet":
                    problems.append(f"{where}: contains the bullet {tok!r} inside its text (units merged?)")
                    break
                key = m.group("key")
                allowed = {sequence(rule.sequence)[0]}
                if own_key is not None and own_key in sequence(rule.sequence, 99):
                    nxt = successor(rule.sequence, own_key)
                    if nxt:
                        allowed.add(nxt)
                if key in allowed:
                    problems.append(f"{where}: contains the marker-shaped token {tok!r} inside its text (units merged?)")
                    break

    def scan_points(points, next_para):
        for pt in points:
            scan(f"point {pt.get('id')}", pt.get("text") or "", next_para, pt.get("key"), pt.get("id"))
            scan(f"point {pt.get('id')} trailing_text", pt.get("trailing_text") or "", next_para, pt.get("key"))
            scan_points(pt.get("sub_points") or [], next_para)

    # one running count per numbering namespace: the guidelines' own, and one per
    # restart heading (an Annex); a section after an Annex goes on from the main count
    running: dict[str, int] = {}
    cur_scope = [""]  # the numbering scope ("3" for 3.10) of the paragraph being scanned
    for a in articles:
        info = narrative.article_restart.get(a.get("id"))
        ns = restart_ns(*info) if info else ""
        for p in a.get("paragraphs") or []:
            number = p.get("number") or ""
            m = next((mm for cand in (number, number + ".") if number
                      and (mm := para_cmp.fullmatch(cand)) and mm.group("number") == number), None)
            if m:
                running[ns] = int(m.group("n"))
                cur_scope[0] = m.groupdict().get("scope") or ""
            nxt = running.get(ns, scheme.first_number - 1) + 1
            scan(f"paragraph {p.get('id')}", p.get("text") or "", nxt, None, p.get("id"))
            scan(f"paragraph {p.get('id')} trailing_text", p.get("trailing_text") or "", nxt, None)
            scan_points(p.get("points") or [], nxt)
    source_ids = narrative.trace
    served_ids = []
    for node, want_id, want_label in _guidance_positions(articles, scheme, narrative, {r.paragraph_id for r in narrative.rows}):
        served_ids.append(want_id)
        if node.get("id") != want_id:
            problems.append(f"node id {node.get('id')!r} does not match its position, which implies {want_id!r}")
        if node.get("label") != want_label:
            problems.append(f"node {want_id}: label {node.get('label')!r} does not match its position, which implies {want_label!r}")
    if source_ids != served_ids:
        missing = [i for i in source_ids if i not in set(served_ids)]
        extra = [i for i in served_ids if i not in set(source_ids)]
        first = next((n for n, (a, b) in enumerate(zip(source_ids, served_ids)) if a != b), min(len(source_ids), len(served_ids)))
        problems.append(
            f"served markers differ from the source's: {len(source_ids)} in source, {len(served_ids)} served; "
            f"missing {missing[:6]}, extra {extra[:6]}, first difference at position {first} "
            f"(source {source_ids[first:first + 1]}, served {served_ids[first:first + 1]})"
        )

    for line_no, text in narrative.heading_like_in_list:
        problems.append(f"body line {line_no} reads like a heading printed inside a list ({text[:70]!r}): declare it in "
                        f"inline_headings, or it is glued onto the end of the item before it")
    # A line that opens like a marker and was not accepted as one. Either the
    # source numbers differently from what the scheme says (a jump, a misread
    # marker: the splitter then folds the whole paragraph into the one before
    # and the id trace, derived the same way, agrees), or it is prose wrapped
    # to a line start, which the scheme must declare in `prose_line_starts`.
    for line_no, text in narrative.unaccepted_markers:
        if not any(text.startswith(p) for p in scheme.prose_line_starts):
            problems.append(
                f"body line {line_no} opens like a marker but was not accepted as one "
                f"(numbering jump or misread marker? declare it in prose_line_starts only if it is prose): {text[:70]!r}"
            )
    if narrative.unclosed_quote and expected_paragraphs is None:
        problems.append("the source's last quotation is unclosed: that is allowed only with a pinned paragraph "
                        "count (expected_paragraphs), which fixes where the document ends")
    for line_no, text in getattr(narrative, "inert_markers", []):
        if any(text.startswith(prefix) for prefix, _reason in getattr(scheme, "inert_marker_ok", ())):
            continue
        problems.append(
            f"body line {line_no} was declared inert (table cell or figure label) but is exactly the next "
            f"paragraph or point marker, so it would have been served as one: {text[:70]!r}"
        )
    if expected_paragraphs is not None:
        numbered = sum(1 for a in articles for p in a.get("paragraphs") or [] if p.get("number"))
        if numbered != expected_paragraphs:
            problems.append(f"{numbered} numbered paragraphs parsed, the registry pins {expected_paragraphs} (wrong page range or a changed PDF?)")

    # --- 2d. headings against the PDF's own typography ----------------------
    # A heading the scheme does not know is glued onto the paragraph above it
    # and every word is still present, so containment is silent. The PDF sets
    # headings apart in a bold or italic face; the lines printed entirely in
    # one must be exactly the headings the splitter found, in order.
    if layout is not None and getattr(layout, "positional_footnotes", False):
        prose = set(scheme.emphasised_prose)
        declared_prose, found_prose = Counter(scheme.emphasised_prose), Counter(x for x in body.emphasis_lines if x in prose)
        if found_prose != declared_prose:
            problems.append(
                f"emphasised prose lines differ from the scheme's declaration: declared but not found "
                f"{dict(declared_prose - found_prose)}, found more often than declared {dict(found_prose - declared_prose)}"
            )
        # A heading wraps onto a second line ("IV. Guidelines on ... the MiFID II compliance" / "function requirements"): that
        # line is the rest of its title, so declaring it prose cuts the title short and leaves the words in a stray unit.
        # A declared prose line that opens with a lower-case letter right under a heading line is read that way.
        heading_lines = {k for first, last in narrative.heading_spans for k in range(first, last + 1)}
        for k in range(1, len(body.lines)):
            line = body.lines[k]
            if line in prose and k - 1 in heading_lines and k not in heading_lines and line[:1].islower():
                problems.append(
                    f"emphasised prose line {line[:50]!r} sits right under a heading and opens in lower case: "
                    f"is it the wrapped second line of that heading's title? (a heading's own line is not declared prose)"
                )
        seen = _canon("".join(x for x in body.emphasis_lines if x not in prose))
        want = _canon("".join(narrative.title_lines + headings))
        if seen != want:
            at = next((i for i, (x, y) in enumerate(zip(seen, want)) if x != y), min(len(seen), len(want)))
            problems.append(
                f"the PDF's bold/italic lines are not the headings the scheme recognises "
                f"(first difference near {seen[at:at + 50]!r} vs {want[at:at + 50]!r})"
            )

    # --- 2c. tables --------------------------------------------------------
    # Containment cannot see a row merged with its neighbour or split in two
    # (every word is still there, in order), so rows are checked directly:
    # the rows the BODY yields are re-derived above (narrative.rows), and what
    # is served must be exactly those, one paragraph per row, text equal to
    # the cells joined by " | ".
    problems += [f"table: {p}" for p in body.table_problems]
    if layout is not None:
        for n in getattr(layout, "heading_footnote_markers", ()):
            if n not in {m for m, _pg, _sz in body.positional_markers}:
                problems.append(f"the layout declares footnote {n} as a heading marker but no marker {n} was read")
    # The author's spaced dashes ("not - to") the scheme keeps are declared; the body must hold
    # exactly those, so a new one cannot slip through as a wrap artefact or the reverse.
    found_dashes = Counter(m.group() for ln in body.lines for m in SPACED_DASH.finditer(ln))
    for first, second in zip(body.lines, body.lines[1:]):  # a dash set at a line end ("do not -" / "also take")
        for m in SPACED_DASH.finditer(first + " " + second):
            if m.start() < len(first) < m.end() and m.group() in scheme.keep_spaced_dashes + scheme.wrapped_compounds:
                found_dashes[m.group()] += 1  # only a declared one: an undeclared break is an ordinary wrap
    if scheme.keep_spaced_dashes or scheme.wrapped_compounds or found_dashes:
        declared = Counter(scheme.keep_spaced_dashes + scheme.wrapped_compounds)
        if (scheme.keep_spaced_dashes or scheme.wrapped_compounds) and found_dashes != declared:
            problems.append(
                f"spaced dashes in the body differ from the scheme's declared list: "
                f"undeclared {dict(found_dashes - declared)}, declared but absent {dict(declared - found_dashes)}"
            )
    served_paras = {p.get("id"): p for a in articles for p in a.get("paragraphs") or []}
    derived_ids = {r.paragraph_id for r in narrative.rows}
    for r in narrative.rows:
        served = served_paras.get(r.paragraph_id)
        if served is None:
            problems.append(f"table row {r.paragraph_id} is in the body but not served (merged into another unit?)")
        elif (served.get("text") or "") != " | ".join(r.cells) or served.get("points"):
            problems.append(f"table row {r.paragraph_id}: served text is not its cells joined by ' | ' ({(served.get('text') or '')[:60]!r})")
    for a in articles:
        for p in a.get("paragraphs") or []:
            if re.fullmatch(r"s.*\.r\d+", p.get("id") or "") and p.get("id") not in derived_ids:
                problems.append(f"paragraph {p.get('id')} is shaped like a table row but the body has no such row")
    kinds = scheme.tables
    row_articles = {r.article_id: r for r in narrative.rows}
    for a in articles:
        kind = kinds.get(a.get("number") or a.get("title") or "")
        if kind is None:
            if a.get("id") in row_articles and kinds:
                problems.append(f"article {a.get('id')} holds table rows but the scheme does not declare its table kind")
            continue
        for r in (r for r in narrative.rows if r.article_id == a.get("id")):
            if len(r.cells) != 2 or not all(c.strip() for c in r.cells):
                problems.append(
                    f"table row {r.paragraph_id} has cells {r.cells!r}: a {kind} table is term | text, anything "
                    f"else is a matrix and needs a design decision"
                )
    derived_tables = {}
    for r in narrative.rows:
        derived_tables.setdefault((r.article_id, r.table), []).append(r.paragraph_id)
    recorded_tables = [(t.get("article"), t.get("table"), t.get("rows")) for t in extraction.get("tables") or []]
    if recorded_tables != [(a, t, ids) for (a, t), ids in derived_tables.items()]:
        problems.append("recorded tables differ from the rows the body yields")
    glossary = [
        {"term": r.cells[0], "text": r.cells[1], "citation_id": r.paragraph_id}
        for r in narrative.rows
        if len(r.cells) == 2 and kinds.get(next((x.get("number") or x.get("title") for x in articles if x.get("id") == r.article_id), "")) == "definition"
    ]
    if (data.get("definitions") or []) != glossary:
        problems.append("served definitions differ from the definition-table rows in the body")

    # The consolidation's marks: an end needs a start, and a start left open at the end of the region is
    # allowed only if the layout says the last span runs to the end. Then every served node's
    # Amendment records must be exactly those of the span it sits in, re-derived from the body.
    active = False
    orphans = 0
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            orphans += 1
        else:
            active = False
    if orphans != getattr(layout, "amendment_orphan_ends", 0):
        problems.append(f"{orphans} amendment marks end a span that was never started; the layout declares "
                        f"{getattr(layout, 'amendment_orphan_ends', 0)}")
    active = False
    for _, ref in body.amendment_marks:
        if ref:
            active = True
        elif not active:
            pass
        else:
            active = False
    if active and not (layout is not None and getattr(layout, "amendment_open_at_end", False)):
        problems.append("an amendment span is never closed (A1 without a following O) and the layout does not "
                        "declare amendment_open_at_end")
    for a in articles:
        for p in a.get("paragraphs") or []:
            for node in _walk_nodes(p):
                got = [x.get("ref") for x in node.get("amendments") or []]
                want = [narrative.amended_ids[node.get("id")]] if node.get("id") in narrative.amended_ids else []
                if got != want:
                    problems.append(f"{node.get('id')}: amendment records {got} do not match its marked span {want}")

    # --- 3. exclusions ----------------------------------------------------
    if body.unreviewed_repairs:
        problems.append(
            f"split-word candidates not reviewed (add to layout.word_repairs or layout.not_splits): "
            f"{body.unreviewed_repairs}"
        )
    # Known limit: repairs applied only to the emphasis lines (narrative_pdf.py, the table path) are not recorded in
    # body.word_repairs, so an entry that matches only there would be reported unused.
    declared = getattr(layout, "word_repairs", None) or ()
    applied = {a for a, _ in body.word_repairs}
    unused = sorted(e for e in declared if " ".join(_parse_repair(e)[0]) not in applied)
    if unused:
        problems.append(f"{data.get('id', '')}: declared word_repairs never applied (stale or mistyped): {unused}")
    # --- 2e. headings that must be served --------------------------------
    # A scheme may declare heading levels whose headings are always served as a title unit. A heading of
    # such a level that opened no article would be in the headings list and nowhere else: its words
    # served by nothing, with every other check clean.
    served_headings = set(narrative.article_heading.values())
    for i, level in enumerate(getattr(narrative, "heading_levels", [])):
        if level in getattr(scheme, "title_unit_levels", ()) and i not in served_headings:
            problems.append(f"heading {headings[i][:60]!r} (level {level}) is declared to be served as a title unit "
                            f"but opened no article, so its words are served nowhere")
    recorded = extraction.get("excluded") or {}
    if dict(recorded) != dict(body.exclusions):
        problems.append(f"recorded exclusions {dict(recorded)} differ from what extraction counted {dict(body.exclusions)}")
    for kind in body.exclusions:
        if kind not in GUIDANCE_EXCLUSION_KINDS:
            problems.append(f"exclusion kind {kind!r} is not a declared kind")
    if [list(r) for r in body.word_repairs] != [list(r) for r in extraction.get("word_repairs") or []]:
        problems.append("recorded word repairs differ from the extractor's")
    if layout is not None and (getattr(layout, "drawn_marker_lines", None) is not None or getattr(layout, "drawn_lists", ())):
        want = {"lines": layout.drawn_marker_lines, "lists": [list(x) for x in layout.drawn_lists]}
        if layout.drawn_paths:
            want["paths"] = {a: list(paths) for a, paths in layout.drawn_paths.items()}
            for anchor, paths in layout.drawn_paths.items():
                for path in paths:
                    if f"p{anchor}{path}" not in ids:
                        problems.append(f"declared drawn marker p{anchor}{path} not served")
        got = getattr(body, "drawn", None) or {}
        if layout.drawn_marker_lines is None:
            want["lines"] = got.get("lines")
        if got != want:
            problems.append(f"glyph-less marker lines/lists found {got}, the layout declares {want}")
        if (extraction.get("drawn_markers") or {}) != got:
            problems.append("recorded drawn markers differ from the extractor's")
    if body.wrapped_hyphens is not None and body.wrapped_hyphens != (extraction.get("wrapped_hyphens") or []):
        problems.append("recorded wrapped-hyphen joins differ from the extractor's")
    if layout is not None:
        pages = layout.last_page - layout.first_page + 1
        for kind in ("header_lines", "page_number_lines"):
            if kind == "header_lines" and not getattr(layout, "has_running_head", True):
                if body.exclusions.get(kind):
                    problems.append(f"header_lines: removed {body.exclusions.get(kind)}, the layout declares no running head")
                # and what was removed as furniture on each page must be nothing but its page number: a
                # head-like line recorded as furniture is a head the declaration says does not exist
                for page, lines in sorted((getattr(body, "furniture", None) or {}).items()):
                    # a page number, or a line the layout declares: a footer pattern (every page), or a
                    # decoration pattern on a declared decoration page (a cover sharing the page with the body)
                    declared = [re.compile(f) for f in getattr(layout, "footer_patterns", ())]
                    if page in getattr(layout, "decoration_pages", ()):
                        declared += [re.compile(d) for d in getattr(layout, "decoration_patterns", ())]
                    # or the text of a declared figure, which is counted (figure_lines) and checked on its own
                    figure_words = (getattr(body, "figure_text", None) or {}).get(page, [])
                    odd = [t for t in lines if not t.strip().isdigit() and not any(d.fullmatch(t) for d in declared)
                           and t not in figure_words]
                    if odd:
                        problems.append(f"page {page}: furniture {odd[:3]} is not a page number, but the layout declares no running head")
                continue
            if kind == "header_lines" and getattr(layout, "positional_footnotes", False):
                # furniture is tagged, not matched by pattern: the region's count of furniture
                # lines other than the page number is declared in the layout, read off the PDF
                if body.exclusions.get(kind) != layout.furniture_lines:
                    problems.append(
                        f"header_lines: removed {body.exclusions.get(kind)} lines of tagged furniture, "
                        f"the layout declares {layout.furniture_lines}"
                    )
                continue
            expected = pages * (getattr(layout, "header_lines_per_page", 1) if kind == "header_lines" else 1)
            if kind == "header_lines" and not getattr(layout, "header_every_page", True):
                if getattr(layout, "header_lines", None) is None:
                    problems.append("the layout has no header on every page but does not declare header_lines")
                    continue
                expected = getattr(layout, "header_lines", None)
            if body.exclusions.get(kind) != expected:
                problems.append(
                    f"{kind}: removed {body.exclusions.get(kind)}, expected one per page ({pages})"
                    if expected == pages else
                    f"{kind}: removed {body.exclusions.get(kind)}, expected {expected} (declared in the layout)")
        if getattr(layout, "amendment_regions", ()):
            if getattr(layout, "amendment_marker_count", None) is None:
                problems.append("the layout has amendment regions but does not declare amendment_marker_count")
            elif body.exclusions.get("amendment_markers") != getattr(layout, "amendment_marker_count", None):
                problems.append(f"amendment_markers: removed {body.exclusions.get('amendment_markers')}, "
                                f"the layout declares {getattr(layout, "amendment_marker_count", None)}")
        declared = getattr(layout, "decoration_count", None)
        if getattr(layout, "repeated_box_headers", None) is not None and body.exclusions.get("repeated_box_headers") != layout.repeated_box_headers:
            problems.append(f"repeated_box_headers: removed {body.exclusions.get('repeated_box_headers')}, "
                            f"the layout declares {layout.repeated_box_headers}")
        if declared is not None and body.exclusions.get("decoration_lines") != declared:
            problems.append(
                f"decoration_lines: removed {body.exclusions.get('decoration_lines')}, the layout declares {declared}"
            )
        problems += _guidance_figure_problems(body, articles, layout)
        if getattr(layout, "footnote_count", None) == 0 and (body.footnotes or body.exclusions.get("footnote_markers")):
            problems.append("the layout declares no footnotes but the extraction found some")
        cited_twice = 0  # a footnote the layout declares as cited more than once: each extra marker is one more removed
        for n in getattr(layout, "repeated_footnote_markers", ()):
            cited_twice += max(0, sum(1 for m, _pg, _sz in body.positional_markers if m == n) - 1)
        if layout.footnote_first is not None and body.exclusions.get("footnote_markers") - cited_twice != len(body.footnotes):
            problems.append("footnote markers removed do not equal footnotes found")
    return problems


# --- Netherlands (BWB toestand XML) -------------------------------------------

_NL_NUMBERING = {"nr", "lidnr", "li.nr", "label"}
_NL_REGIONS = ("intitule", "aanhef", "body", "annex", "footnote", "closing")


_NL_INLINE = frozenset({"nadruk", "intref", "extref", "redactie", "sup", "inf"})


def _nl_words(el, out, where):
    """Append the source text of `el` to `out` (a list of (fragment, where)),
    written independently of sources/nl/bwb.py. meta-data, numbering tags and
    graphics are dropped, a footnote leaves a marker, and every element that is
    not inline text starts and ends a word (so "G."+"Zalm" are two words but
    "artikel 3:9"+"," stay one). That boundary is the sentinel "\\x00", not a space:
    a punctuation mark that directly follows it belongs to the word before it
    (`</organisatie>, <naam>` reads "Financiën," not "Financiën ,")."""
    if el.tag in ("artikel", "bijlage"):
        where = f"{el.tag} {(el.findtext('kop/nr') or '').strip()}"
    block = el.tag not in _NL_INLINE
    if block:
        out.append(("\x00", where))
    out.append((el.text or "", where))
    for child in el:
        if child.tag == "noot":
            out.append((f" [noot {(child.findtext('noot.nr') or '').strip()}]", where))
        elif child.tag not in _NL_NUMBERING and child.tag not in ("meta-data", "plaatje", "noot.al"):
            _nl_words(child, out, where)
        out.append((child.tail or "", where))
    if block:
        out.append(("\x00", where))


def _nl_tokens(pieces):
    """[(word, where)] from fragments: split the joined text, mapping each word back to its fragment."""
    text, bounds = "", []
    for fragment, where in pieces:
        text += fragment
        bounds.append((len(text), where))
    from bisect import bisect_left

    ends = [e for e, _ in bounds]
    tokens, previous_end = [], 0
    for m in re.finditer(r"[^\s\x00]+", text):
        where = bounds[min(bisect_left(ends, m.start() + 1), len(bounds) - 1)][1]
        gap = text[previous_end:m.start()]
        if tokens and gap and set(gap) == {"\x00"} and m.group()[0] in ",.;:":
            tokens[-1] = (tokens[-1][0] + m.group(), tokens[-1][1])
        else:
            tokens.append((m.group(), where))
        previous_end = m.end()
    return tokens


def _nl_numbers(el, out):
    """Printed numbers in document order: structure, article, lid, list marker, bijlage."""
    from sources.nl.bwb import point_key

    for child in el:
        if child.tag == "meta-data":
            continue
        nr = None
        if child.tag in ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf", "artikel", "bijlage"):
            nr = (child.findtext("kop/nr") or "").strip()
        elif child.tag == "lid":
            nr = (child.findtext("lidnr") or "").strip()
        elif child.tag == "li":
            nr = point_key(child.findtext("li.nr") or "")
        if nr:
            out.append(nr)
        _nl_numbers(child, out)


def _nl_served_numbers(data):
    out = []

    def points(items):
        for p in items:
            if p.get("key"):
                out.append(p["key"])
            points(p.get("sub_points", []))

    def paragraph(p):
        if p.get("number"):
            out.append(p["number"])
        points(p.get("points", []))

    arts = {a["id"]: a for a in data.get("articles", [])}

    def walk(nodes):
        for item in nodes:
            if "article" in item:
                a = arts[item["article"]]
                out.append(a["number"])
                for p in a.get("paragraphs", []):
                    paragraph(p)
            else:
                if item.get("number"):
                    out.append(item["number"])
                walk(item["children"])

    walk(data.get("structure", []))
    for annex in data.get("annexes", []):
        if annex.get("printed_number"):
            out.append(annex["printed_number"])
        for part in annex.get("parts", []):
            points(part.get("items", []))
    return out


_NL_KINDS = ("heading", "text", "table", "continuation", "entry", "footnote")


def _nl_citation_problems(units):
    """Every label the gateway serves must be a citation a caller can type back: two different labels must not fold to
    the same citation (`sources/nl/labels.py::fold`: case, `tweede lid` / `lid 2`, `onderdeel` / `onder`, quotes), else
    typing one of them selects the other. The round trip itself (through `adapter.resolve` and `get`) is tested per
    document in sources/nl/tests/test_nl_documents.py."""
    from sources.nl import labels

    folded = {}
    for u in units:
        folded.setdefault(labels.fold(u["label"]), set()).add(u["label"])
    clash = sorted(sorted(group) for group in folded.values() if len(group) > 1)
    return [f"labels {group} are the same citation once case, ordinals and quotes are folded" for group in clash[:10]]


def _nl_remark_texts(root):
    """The BWB editorial remarks (`opmerkingen-inhoud`) of a toestand, counted straight from the XML."""
    return sorted(" ".join(" ".join(o.itertext()).split()) for o in root.iter("opmerkingen-inhoud"))


def _nl_remark_problems(root, data, units):
    """Every BWB remark is served (`notes`, on the node it belongs to) or the gate says so: the served texts must equal the
    source's, and every unit of an article must carry that article's remarks."""
    served = list(data.get("notes") or [])
    for a in data.get("articles", []):
        served += a.get("notes", [])
    annexes = data.get("annexes", [])
    for a in annexes:
        served += a.get("notes", [])

    def nodes(items):
        for n in items:
            if "article" not in n:
                yield n
                yield from nodes(n["children"])

    for n in nodes(data.get("structure", [])):
        served += n.get("notes", [])
    problems = []
    wanted = _nl_remark_texts(root)
    if sorted(served) != wanted:
        problems.append(f"BWB remarks: source has {len(wanted)}, output serves {len(served)} (or their words differ)")
    for a in data.get("articles", []):
        mine = [u for u in units if u["id"] == a["id"] or u["id"].startswith(a["id"] + "/")]
        if any(list(u.get("notes") or []) != a.get("notes", []) for u in mine):
            problems.append(f"article {a['id']}: its units do not all carry the article's BWB remarks")
    # the amending acts behind the not-yet-in-force articles (the only pending-amendment flag the toestand has) are all counted
    pending = Counter((el.get("bron", ""), el.get("inwerking", "")) for el in root.iter("artikel") if el.get("status") == "nogniet")
    recorded = Counter({(p["bron"], p["in_force_from"]): p["articles"] for p in data.get("pending_amendments", [])})
    if pending != recorded:
        problems.append(f"pending amending acts: source has {dict(pending)}, output records {dict(recorded)}")
    return problems


def _nl_leaf_problems(root, data):
    """A lid / li that is only an editorial "vervallen" note is marked `status` "vervallen", counted from the source."""
    def repealed(el):
        body = [c for c in el if c.tag not in ("meta-data", "li.nr", "lidnr")]
        if len(body) != 1 or body[0].tag != "al":
            return False
        reds = [c for c in body[0] if c.tag == "redactie"]
        return (len(reds) == 1 and len(body[0]) == 1 and not (body[0].text or "").strip()
                and "vervallen" in " ".join("".join(reds[0].itertext()).split()).lower()
                and (reds[0].tail or "").strip() in ("", ".", ";", ","))

    wanted = sum(1 for el in root.iter() if el.tag in ("lid", "li") and repealed(el))

    def served(points):
        return sum((p.get("status") == "vervallen") + served(p.get("sub_points", [])) for p in points)

    got = 0
    for a in data.get("articles", []):
        for p in a["paragraphs"]:
            got += (p.get("status") == "vervallen") + served(p.get("points", []))
    for annex in data.get("annexes", []):
        for part in annex["parts"]:
            got += served(part["items"])
    return [] if wanted == got else [f"repealed leden/items: source has {wanted}, output marks {got} as vervallen"]


def _nl_definition_problems(root, data, units):
    """A definition is cited by its term and must be served whole: for each definition site in the source (a lid-less
    article's `al` led by an emphasised term, with the lists and the closing words that follow it up to the next
    definition; or a keyless list item of a lid led by one), the words of the units cited by that term equal the words of
    the whole site. Catches a closing clause orphaned from its definition (Wft 1:1 "dochteronderneming")."""
    from sources.nl import bwb, labels

    problems = []

    def words(*els):
        pieces = []
        for el in els:
            _nl_words(el, pieces, "definition")
        return [w for w, _ in _nl_tokens(pieces)]

    def served(label):
        return [w for u in units if u["label"] == label or label in u.get("ancestor_refs", ())
                for w in " ".join(str(u.get("text") or "").split("|")).split()]

    twins = Counter(a.findtext("kop/nr") for a in root.iter("artikel"))
    for art in root.iter("artikel"):
        number = (art.findtext("kop/nr") or "").strip()
        if twins[number] > 1 or any(c.tag == "lid" for c in art):
            continue
        label = labels.article_label(number)
        kids = [c for c in art if c.tag not in ("kop", "meta-data")]
        site = None
        sites = []
        for kid in kids:
            term = bwb.Walker.term_of(kid) if kid.tag == "al" else ""
            if term:
                site = [term, [kid]]
                sites.append(site)
            elif site is not None and kid.tag in ("lijst", "al", "table"):
                site[1].append(kid)
            else:
                site = None
        for term, els in sites:
            want, got = words(*els), served(labels.definition_label(label, term))
            if want != got:
                problems.append(f"definition {term!r} of {label}: the units cited by its term do not hold the whole definition "
                                f"({len(want)} source words, {len(got)} served; first source word not served: "
                                f"{next((w for w in want if w not in got), None)!r})")
    return problems[:20]


def _nl_defect_problems(root, data, structure_tags):
    """The known defects of the BWB text (sources/nl/source_defects.py) equal the ones found in the toestand, both ways,
    for the current consolidation of a document (a dated toestand has the defects of its own date, not claimed)."""
    from sources.nl import bwb, source_defects

    doc = data["document"]["id"]
    if (data["document"].get("toestand") or {}).get("dated_request"):
        return []
    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    numbers = {(a.findtext("kop/nr") or "").strip().lower() for a in root.iter("artikel")}
    found = set()
    for annex in body.iter("bijlage"):
        nr = (annex.findtext("kop/nr") or "").strip() or bwb.Walker.derived_number(annex)
        name = f"bijlage {nr}" if nr else "bijlage"
        for al in annex.iter("al"):
            match = bwb._ENTRY.match(" ".join("".join(al.itertext()).split()))
            if match:
                number = re.sub(r"^artikel\s+", "", match.group(0), flags=re.I).strip().lower()
                if number not in numbers:
                    found.add(("bijlage_names_missing_article", f"{name}: {number}"))

    def empty(el):
        for child in el:
            if child.tag in structure_tags:
                if child.get("status", "goed") == "goed" and not any(True for _ in child.iter("artikel")):
                    kop = child.find("kop")
                    yield f"{bwb.HEADING_LABEL[child.tag]} {(kop.findtext('nr') or '').strip()}".strip()
                yield from empty(child)

    for part in body:
        if part.tag in ("wettekst", "regeling-tekst"):
            found |= {("empty_heading", s) for s in empty(part)}
    declared = source_defects.declared(doc)
    problems = [f"source defect not declared in sources/nl/source_defects.py: {kind} {subject!r}" for kind, subject in sorted(found - declared)]
    # a document with no recorded toestand (an in-memory slice in a test) is not a whole consolidation: it cannot be missing a defect
    if (data["document"].get("toestand") or {}).get("toestand_id"):
        problems += [f"declared source defect no longer in the source (delete it): {kind} {subject!r}" for kind, subject in sorted(declared - found)]
    return problems


def check_nl_document(root, data, units) -> list[str]:
    """Every word of a BWB toestand must be served, in order, and nothing else.

    `root` is the parsed toestand XML, `data` the output JSON, `units` what
    `gateway.adapters.nl.provisions()` serves for it. Per region (intitule,
    aanhef, body, annex, footnotes, closing) the ordered word sequence of the
    source is compared with the ordered words of the served units: stronger than
    containment, it also sees dropped, invented, duplicated and reordered words.
    The numbers (articles, leden, list markers, headings, bijlagen) are compared
    as a second ordered sequence, and the counts of articles, leden, headings,
    repealed / not-yet-in-force articles and graphics are reconciled. Ids must be
    unique, every unit labelled, and every label (citation) borne by one node only.

    Does NOT prove: that the structure (which lid a list belongs to) is the
    source's rather than a plausible one with the same words in the same order;
    that divisie numbers (carried only in labels) are right; that BWB's own
    consolidation is correct. Whitespace and non-breaking spaces are ignored.
    """
    problems = []
    ids = [u["id"] for u in units]
    if not units:
        problems.append("document serves NO units at all")
    problems += [f"duplicate unit id {i!r}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [f"unit {u['id']!r} has no label" for u in units if not u.get("label")]
    # A label is a citation: one label, one node. A node served in pieces (lead text, then its
    # closing words) and an article's own heading unit share the node's label by design.
    article_ids = {a["id"] for a in data.get("articles", [])}
    # Two categories of unit may carry the label of the node they belong to, and no others: the closing words of a node
    # served in pieces (`kind` "continuation"), and an article's own heading unit (id == article id). Both are declared
    # by `kind`; any other repeated label is two citations for two nodes.
    problems += [f"unit {u['id']!r} has no known kind ({u.get('kind')!r})" for u in units if u.get("kind") not in _NL_KINDS]
    labelled = Counter(u["label"] for u in units if u.get("label") and u.get("kind") != "continuation" and u["id"] not in article_ids)
    problems += [f"label {label!r} is shared by {n} units" for label, n in sorted(labelled.items()) if n > 1]
    problems += [f"unit {u['id']!r} is a closing piece but not a /closing unit" for u in units if (u.get("kind") == "continuation") != u["id"].endswith("/closing")]
    problems += _nl_citation_problems(units)
    problems += [f"unit without id: {u.get('label')!r}" for u in units if not u.get("id")]

    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    if body is None:
        return problems + ["source has no wet-besluit/regeling"]

    def region_of(tag):
        return {"aanhef": "aanhef", "wettekst": "body", "regeling-tekst": "body", "bijlage": "annex",
                "wetsluiting": "closing", "regeling-sluiting": "closing"}.get(tag)

    pieces = {r: [] for r in _NL_REGIONS}
    _nl_words(wetgeving.find("intitule"), pieces["intitule"], "intitule")
    for child in body:
        region = region_of(child.tag)
        if region:
            _nl_words(child, pieces[region], child.tag)
    for note in root.iter("noot"):
        for al in note.findall("noot.al"):
            _nl_words(al, pieces["footnote"], f"noot {(note.findtext('noot.nr') or '').strip()}")
    source = {r: _nl_tokens(p) for r, p in pieces.items()}

    for region in _NL_REGIONS:
        served = [w for u in units if u.get("region") == region for w in " ".join(str(u.get("text") or "").split("|")).split()]
        wanted = source[region]
        if [w for w, _ in wanted] == served:
            continue
        n = next((i for i, (w, _) in enumerate(wanted) if i >= len(served) or served[i] != w), len(wanted))
        near = wanted[n][1] if n < len(wanted) else (wanted[-1][1] if wanted else "start")
        problems.append(
            f"{region}: served words differ from the source at word {n} (near {near}): "
            f"source {[w for w, _ in wanted[max(n - 3, 0):n + 5]]} vs served {served[max(n - 3, 0):n + 5]} "
            f"({len(wanted)} source words, {len(served)} served)"
        )

    wanted_numbers, served_numbers = [], _nl_served_numbers(data)
    _nl_numbers(body, wanted_numbers)
    if wanted_numbers != served_numbers:
        n = next((i for i, w in enumerate(wanted_numbers) if i >= len(served_numbers) or served_numbers[i] != w), len(wanted_numbers))
        problems.append(
            f"numbering differs at item {n}: source {wanted_numbers[max(n - 2, 0):n + 3]} "
            f"vs served {served_numbers[max(n - 2, 0):n + 3]}"
        )

    structure_tags = ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf")

    def count_nodes(nodes):
        return sum(1 + count_nodes(n["children"]) for n in nodes if "article" not in n)

    articles = data.get("articles", [])
    checks = {
        "artikel": (sum(1 for _ in body.iter("artikel")), len(articles)),
        "lid": (sum(1 for _ in body.iter("lid")), sum(1 for a in articles for p in a["paragraphs"] if p["number"])),
        "structure headings": (sum(1 for t in structure_tags for _ in body.iter(t)), count_nodes(data.get("structure", []))),
        "bijlage": (sum(1 for _ in body.iter("bijlage")), len(data.get("annexes", []))),
        "vervallen artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "vervallen"),
            sum(1 for a in articles if a["type"] == "vervallen"),
        ),
        "nog niet in werking artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "nogniet"),
            sum(1 for a in articles if a["type"] == "nog_niet_in_werking"),
        ),
        "graphics": (sum(1 for _ in root.iter("plaatje")), len(data.get("graphics_omitted", []))),
    }
    problems += [f"{what}: source has {a}, output has {b}" for what, (a, b) in checks.items() if a != b]
    problems += _nl_remark_problems(root, data, units)
    problems += _nl_leaf_problems(root, data)
    problems += _nl_definition_problems(root, data, units)
    problems += _nl_defect_problems(root, data, structure_tags)
    return problems
