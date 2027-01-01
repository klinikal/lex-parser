"""Walk CLML XML into the shared schema.

CLML (Crown Legislation Markup Language) is what legislation.gov.uk serves
at {document}/data.xml. Unlike the EUR-Lex ELI HTML the EU parser handles,
it is typed and authoritative: provisions are real elements with real ids,
so this module dispatches on element names rather than inferring structure
from CSS classes.

This module owns STRUCTURE ONLY. All text extraction goes through
sources.uk.amendments — see its docstring for why.

Every element is namespaced. Always use the NS prefix or a '{*}' wildcard;
a bare find('Pnumber') silently returns None.

BlockAmendment is a trap that looks structural but isn't: CLML wraps text
that amends ANOTHER instrument in <BlockAmendment>, and the quoted material
inside is full P1/P2/P3 elements — indistinguishable from real provisions by
tag name alone. The reliable discriminator, confirmed across every real
document checked: a quoted provision inside a BlockAmendment never carries
an `id` attribute, while every real provision of this instrument always
does. So "is a provision" here means "is a P1..P5 element carrying an id",
and the walker never uses a recursive `.iter()` over provision tags for
exactly this reason — a direct-children walk can't wander into a
BlockAmendment's interior by accident.
"""

import re
import unicodedata
from collections import Counter
import xml.etree.ElementTree as ET

from common.schema import AnnexPart
# The shared dataclasses plus UK-only `status` (see sources/uk/schema.py), under the shared names.
from sources.uk.schema import UkAnnex as Annex, UkArticle as Article, UkParagraph as Paragraph, UkPoint as Point
from sources.uk.amendments import (
    build_commentary_index,
    lead_and_trailing_text,
    merge_amendments,
    number_amendments,
    dropped_children,
    inline_pending_pairs,
    number_of,
    plain_text,
    text_of,
)

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"
UKM = "{http://www.legislation.gov.uk/namespaces/metadata}"
DC = "{http://purl.org/dc/elements/1.1/}"
DCT = "{http://purl.org/dc/terms/}"

# Provision levels, outermost first. Used for "what can nest inside this?"
# rather than for inferring depth — CLML skips levels freely (a P3 can sit
# directly under a P1para), so depth is discovered, never assumed.
LEVELS = ("P1", "P2", "P3", "P4", "P5")

_URI_UNIT_RE = re.compile(r"/\d{4}/\d+/(?P<unit>[a-z]+)/", re.IGNORECASE)
_DOC_ID_RE = re.compile(r"/(?P<type>[a-z]+)/(?P<year>\d{4})/(?P<number>\d+)", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")

# CLML represents some characters as an empty element carrying a Name
# attribute rather than as a literal character in the text — real:
# <Number>PART<Character Name="NonBreakingSpace"/>1</Number> (EMR Schedule
# 2A). Every text-extraction path here uses itertext(), which reads an
# element's OWN .text/.tail, not its attributes — so an untouched
# <Character> silently contributes nothing, gluing "PART" straight onto "1"
# ("Part1"). Normalizing every <Character> to its real character, once,
# right after parsing, means .text/.text_of/_render_text all pick it up for
# free with no special-casing anywhere else.
#
# The vocabulary here is entirely typographic (spaces, hyphens, an
# ellipsis) — it can never carry semantic content. Some Names are not
# literal Unicode character names ("NonBreakingSpace" isn't the Unicode
# name "NO-BREAK SPACE") and are kept in an explicit map tried first;
# everything else is resolved via unicodedata.lookup() on the CamelCase
# name split into spaced uppercase ("EnSpace" -> "EN SPACE"). If a Name
# resolves neither way, we do NOT abort the whole parse over one
# typographic glyph: a single space is substituted (never worse than the
# old silent-drop behaviour that motivated this guard) and the element is
# tagged with UNRESOLVED_CHARACTER_ATTR so sources.uk.invariants.check_uk_document
# surfaces it as an "incomplete" problem instead of staying silent —
# fail-loud about the gap, without making the gap fail-total.
_NAMED_CHARACTERS = {
    "NonBreakingSpace": " ",  # NO-BREAK SPACE
    "NonBreakingHyphen": "‑",  # NON-BREAKING HYPHEN
    "Ellipsis": "…",  # HORIZONTAL ELLIPSIS
}

# Set on a <Character> element when its Name resolved via neither the
# explicit map nor unicodedata.lookup(). Read by
# sources.uk.invariants.check_uk_document, which is handed the same
# freshly-loaded, already-normalized root.
UNRESOLVED_CHARACTER_ATTR = "_unresolved_character_name"

_CAMEL_SPLIT_RE = re.compile(r"(?<!^)(?=[A-Z])")


def _resolve_character(name):
    """Best-effort single character for a <Character Name=...>, or None."""
    if name in _NAMED_CHARACTERS:
        return _NAMED_CHARACTERS[name]
    spaced = _CAMEL_SPLIT_RE.sub(" ", name or "").upper()
    try:
        return unicodedata.lookup(spaced)
    except KeyError:
        return None


def _normalize_characters(root):
    for element in root.iter(f"{NS}Character"):
        name = element.get("Name")
        resolved = _resolve_character(name)
        if resolved is None:
            element.text = " "
            element.set(UNRESOLVED_CHARACTER_ATTR, name or "")
        else:
            element.text = resolved
    return root


def load(xml_path):
    """Parse a CLML file and return its root <Legislation> element."""
    return _normalize_characters(ET.parse(str(xml_path)).getroot())


_DUP_SUFFIX_RE = re.compile(r"-dup\d+$")


def dup_id(base, n) -> str:
    """The id of the n-th (n >= 2) use of a source id the document repeats."""
    return f"{base}-dup{n}"


def source_id_of(emitted_id, known_ids) -> str:
    """The source id an emitted unit's id stands for. An id the source itself
    contains is its own; otherwise a "-dup<n>" key maps back to the id it
    repeats. Generated ids ("-dup<n>", "-text-<n>", "-wrapper<n>") never take
    an id the source has, so a real id that merely ends in "-dup2" is safe."""
    return emitted_id if emitted_id in known_ids else _DUP_SUFFIX_RE.sub("", emitted_id)


def source_ids(root) -> frozenset:
    """Every id the source document uses, on any element."""
    return frozenset(e.get("id") for e in root.iter() if e.get("id"))


def unit_noun(element, default="regulation") -> str:
    """The native word for this provision — "regulation", "section", "article".

    Read from the element's own DocumentURI path segment, which is
    authoritative and per-node. Deliberately not derived from the document
    type: FSMA is an Act (sections) whose schedules nonetheless contain
    nodes published under /regulation/.
    """
    uri = element.get("DocumentURI") or element.get("IdURI") or ""
    match = _URI_UNIT_RE.search(uri)
    return match.group("unit").lower() if match else default


def _text(element):
    """Direct text of an element, ignoring namespace noise.

    Collapses internal whitespace runs too (not just the edges) — CLML's
    own pretty-printing indentation, and a normalized <Character
    Name="NonBreakingSpace"/> (see _normalize_characters), can otherwise
    leave a raw newline/NBSP sitting in the middle of a value like a
    Number or Title.
    """
    if element is None:
        return ""
    return _WHITESPACE_RE.sub(" ", "".join(element.itertext())).strip()


def document_metadata(root) -> dict:
    """Document-level facts from ukm:Metadata and the prelims.

    Dates are carried verbatim as printed strings, not parsed: CLML stores
    them as prose ("18th July 2017"), and ComingIntoForce is frequently not
    a date at all ("in accordance with regulation 1").
    """
    identifier = _text(root.find(f".//{DC}identifier"))
    match = _DOC_ID_RE.search(identifier)
    doc_id = (
        f"{match.group('type')}/{match.group('year')}/{match.group('number')}"
        if match
        else identifier
    )

    category = root.find(f".//{UKM}DocumentCategory")
    main_type = root.find(f".//{UKM}DocumentMainType")

    return {
        "jurisdiction": "UK",
        "id": doc_id,
        "title": _text(root.find(f".//{DC}title")),
        "type": category.get("Value") if category is not None else None,
        "document_main_type": main_type.get("Value") if main_type is not None else None,
        "extent": root.get("RestrictExtent"),
        "made": _text(root.find(f".//{NS}MadeDate")).replace("Made", "", 1).strip(),
        "laid": _text(root.find(f".//{NS}LaidDate")).replace("Laid before Parliament", "", 1).strip(),
        "coming_into_force": _text(root.find(f".//{NS}ComingIntoForce"))
        .replace("Coming into force", "", 1)
        .strip(),
        "valid_date": _text(root.find(f".//{DCT}valid")),
        "source_url": identifier,
    }


def _title_text(element):
    """A heading's text. One with a pending substitution in it (<Repeal RetainText> beside its
    <Addition>) is rendered by the amendments module, in the current pending view."""
    if element is not None and any(any(inline_pending_pairs(node)) for node in element.iter()):
        return plain_text(element)
    return _text(element)


_SPACE_BEFORE_PUNCTUATION_RE = re.compile(r"\s+([,;:]|\.(?!\.))")


def parse_preliminary(root) -> str:
    """The prelims: long title, enacting text, and the powers relied on.

    UK legislation has no recitals; this is the nearest equivalent and is
    where the making authority and the enabling Act are stated.
    """
    for tag in ("SecondaryPrelims", "PrimaryPrelims", "EUPrelims"):
        prelims = root.find(f".//{NS}{tag}")
        if prelims is not None:
            # sibling title lines keep their word boundaries; a footnote marker between a word and the
            # comma that follows it ("... Act 2000 <CommentaryRef/>, hereby") leaves no space before it
            return _SPACE_BEFORE_PUNCTUATION_RE.sub(r"\1", plain_text(prelims))
    return ""


def parse_explanatory_notes(root) -> list[str]:
    """Explanatory notes, one string per paragraph.

    Not law — they explain the instrument's effect and are explicitly not
    part of it — but useful context for a research agent, so they are kept
    separate from the body rather than mixed into it.
    """
    notes = root.find(f".//{NS}ExplanatoryNotes")
    if notes is None:
        return []
    return [t for t in (plain_text(p) for p in notes.findall(f"{NS}P")) if t]


def _child_provisions(container):
    """Provision elements directly inside a container, in document order.

    Returns whatever level is actually present rather than a fixed one:
    CLML skips levels (a P3 sits directly under a P1para when the provision
    has no numbered subsections), so requiring P2 before P3 would silently
    drop every such point list. Only direct children are ever considered —
    never a recursive search — so a <BlockAmendment> sibling (quoting
    another instrument's provisions) can't be wandered into by accident.
    """
    return [child for child in container if child.tag.split("}")[-1] in LEVELS]


def _is_own_provision(element) -> bool:
    """True for a real provision (or schedule) of this instrument, false for
    one quoted inside a <BlockAmendment> (another instrument's text, being
    substituted/inserted/repealed by this one).

    An id-less P1/P2/P3/Schedule is EXPECTED here, not an error: every quoted
    element lacks one, every real one always has one (derived from
    DocumentURI). Skipping it is deliberate and silent by design, not a
    dropped-and-forgotten case — hence this named check instead of an inline
    `if not element.get("id")`.
    """
    return bool(element.get("id"))


def _para_container_tag(provision):
    """The tag name of the <PNpara> child(ren) holding a provision's text
    and nested provisions, e.g. "{...}P3para", or None if it has none."""
    for level in LEVELS:
        if provision.find(f"{NS}{level}para") is not None:
            return f"{NS}{level}para"
    return None


def _para_children(provision, tag):
    """Direct children of EVERY PNpara sibling matching `tag`, concatenated
    in document order, with any non-provision sibling that sits BETWEEN two
    of them (a <Formula> or <Tabular>) spliced in at its own position.

    A provision usually has exactly one PNpara, but real documents (PSRs
    regulation 106(3)(c)) split one provision's text across two P3para
    siblings — a lead sentence in the first, then nested P4 sub-points and
    a closing sentence in the second. `provision.find()` only ever sees
    the first, silently dropping the second's P4s entirely. `findall()`
    plus concatenation treats every matching sibling as one logical
    container, which lead_and_trailing_text and _child_provisions both
    already accept (they only ever iterate the children they're given —
    a plain list works exactly like an Element's children would).

    That includes a nested provision (P2..P5) between two PNparas: spliced
    in, _child_provisions picks it up as a child instead of it being lost.

    A sibling that sits between two PNparas is mid-text, not trailing
    (real: ITA 2007 section-219-2, a formula between "multiplying that
    amount by the fraction—" and its "where—" key; section-243-4, a table
    between a lead-in and a closing sentence). Appending it after all the
    paragraph text, as _sibling_text does for siblings AFTER the last
    PNpara, moves it out of reading order. Splicing it in here lets
    lead_and_trailing_text place it with everything else.
    """
    containers = [i for i, child in enumerate(provision) if child.tag == tag]
    last = containers[-1] if containers else -1
    children = []
    for i, child in enumerate(provision):
        if child.tag == tag:
            children.extend(list(child))
        elif i < last and child.tag.split("}")[-1] != "Pnumber":
            children.append(child)
    return children


def _sibling_text(element, container_tag, commentaries):
    """Text from `element`'s own children that FOLLOW its last PNpara
    (identified by `container_tag`), other than its Pnumber — e.g. a <Tabular>
    sitting as a SIBLING of P2para rather than nested inside it (real:
    PSRs schedule-3-paragraph-2-2, an initial-capital-requirements table).
    lead_and_trailing_text only ever looks inside the PNpara(s), so this
    content is otherwise invisible to every caller here. Folded into the
    provision's own trailing_text — a dedicated schema field for it was
    considered and rejected as not worth rippling into the EU side for one
    table in one document (see report).
    """
    parts = []
    amendments = []
    children = list(element)
    last = max((i for i, c in enumerate(children) if c.tag == container_tag), default=-1)
    for child in children[last + 1:]:
        if child.tag.split("}")[-1] == "Pnumber":
            continue
        text, found = text_of(child, commentaries)
        if text:
            parts.append(text)
        amendments.extend(found)
    return " ".join(parts), amendments


def _with_sibling_text(element, container_tag, commentaries, trailing, amendments):
    """Fold `_sibling_text`'s findings into an already-computed
    (trailing, amendments) pair, in the order they'd appear in the source."""
    extra_text, extra_amendments = _sibling_text(element, container_tag, commentaries)
    if extra_text:
        trailing = f"{trailing} {extra_text}".strip()
    return trailing, amendments + extra_amendments


# Dot fill is what CLML prints where text has been omitted: ". . . . ." or "...".
_DOT_FILL_RE = re.compile(r"[\s.\u2026]+")

# CLML's own Status attribute values, as Point.status words.
_CLML_STATUS = {"repealed": "repealed", "prospective": "prospective"}


def provision_status(element, commentaries, text="", has_content=False, inherited="") -> str:
    """Point.status for a provision element, from CLML's own markup only.

    In priority order: a Status attribute on the element (or the P1group /
    Schedule around it, passed as `inherited`); a number wrapped in
    <Repeal RetainText="true"> ("repeal_pending") or in an <Addition> whose
    ChangeId is the SubstitutionRef of such a repeal ("insertion_pending"),
    the two halves of a substitution not yet fully in force; and a unit whose
    entire text is dot fill with nothing nested under it ("repealed"). Empty
    when none applies. Nothing is read from the prose of a commentary note.
    """
    status = inherited or _CLML_STATUS.get((element.get("Status") or "").lower(), "")
    if status:
        return status
    number = element.find(f"{NS}Pnumber")
    if number is not None:
        if any(r.get("RetainText") == "true" for r in number.iter(f"{NS}Repeal")):
            return "repeal_pending"
        pending = getattr(commentaries, "pending_substitutions", frozenset())
        for tag in ("Addition", "Substitution"):
            if any(w.get("ChangeId") in pending for w in number.iter(f"{NS}{tag}")):
                return "insertion_pending"
    if _text_is_all_retained_repeal(element):
        return "repeal_pending"
    if text and _DOT_FILL_RE.fullmatch(text) and not has_content:
        return "repealed"
    return ""


_PARA_TAG_RE = re.compile(r"P[1-5]para$")


def _text_is_all_retained_repeal(element) -> bool:
    """True when every word of the provision's OWN text (nested provisions
    excluded) sits inside <Repeal RetainText="true">: the repeal is enacted
    but the text is kept until it is fully in force (reg 77(3)(b))."""
    total, covered = [], []
    for para in element:
        if not _PARA_TAG_RE.search(para.tag):
            continue
        for child in para:
            if child.tag.split("}")[-1] in LEVELS:
                continue
            total.append("".join("".join(child.itertext()).split()))
            covered.extend(
                "".join("".join(r.itertext()).split())
                for r in child.iter(f"{NS}Repeal")
                if r.get("RetainText") == "true"
            )
    whole = "".join(total)
    return bool(whole) and whole == "".join(covered)


def _item_is_all_retained_repeal(item) -> bool:
    """A list item whose every own word sits in <Repeal RetainText="true">: the whole entry is repealed
    but kept until the repeal is in force (FSMA s 131AB(1) "financial instrument")."""
    total, covered = [], []
    for para in item.findall(f"{NS}Para"):
        for child in para:
            if _is_list(child):
                continue
            total.append("".join("".join(child.itertext()).split()))
            covered.extend(
                "".join("".join(r.itertext()).split())
                for r in child.iter(f"{NS}Repeal")
                if r.get("RetainText") == "true"
            )
    whole = "".join(total)
    return bool(whole) and whole == "".join(covered)


def _item_is_all_pending_addition(item, commentaries) -> bool:
    """A list item whose every own word sits in an <Addition> that is the replacement half of a pending
    substitution (its ChangeId is the SubstitutionRef of a retained <Repeal>): the entry exists only as part of
    wording not yet in force (FSMA s 347(8A) "designated senior management function", the items that replace its
    lead-in). Words inside an Addition that is already in force do not count."""
    pending = getattr(commentaries, "pending_substitutions", frozenset())
    if not pending:
        return False
    total, covered = [], []
    for para in item.findall(f"{NS}Para"):
        for child in para:
            if _is_list(child):
                continue
            total.append("".join("".join(child.itertext()).split()))
            covered.extend(_pending_addition_text(child, pending))
    whole = "".join(total)
    return bool(whole) and whole == "".join(covered)


def _pending_addition_text(element, pending) -> list[str]:
    """The text (whitespace removed) of the outermost pending-replacement <Addition>s under `element`."""
    if (element.tag == f"{NS}Addition" and element.get("ChangeId") in pending
            and not any(r.get("RetainText") == "true" for r in element.iter(f"{NS}Repeal"))):
        # (one Addition can also wrap the old words and the new, with the same ChangeId: not the replacement alone)
        return ["".join("".join(element.itertext()).split())]
    return [text for child in element for text in _pending_addition_text(child, pending)]


def is_definition_list(element) -> bool:
    """A glossary list: <UnorderedList Class="Definition"> (reg 3(1) of the MLRs,
    reg 2(1) of the PSRs). The parser emits each of its items as a Point."""
    return element.tag == f"{NS}UnorderedList" and element.get("Class") == "Definition"


def _is_list(element) -> bool:
    return element.tag in (f"{NS}UnorderedList", f"{NS}OrderedList")


_OPENING_TERM_RE = re.compile(r"[\u201c\"]([^\u201d\"]+)[\u201d\"]")


def _list_item_points(list_element, commentaries, parent_label, id_for, first=1) -> list[Point]:
    """One Point per <ListItem>. A lettered item keeps its printed marker as
    `key` (NumberOverride); a definition has none, so its key is empty and its
    label names the term (its <Term>, else the quoted term the entry opens with),
    or, for an entry with no term (a repealed "..." entry), its position in the
    provision's definitions: "definition 7", the same number as in its id.
    Lists nested in the item become its sub_points."""
    points = []
    taken = set()
    for position, item in enumerate(list_element.findall(f"{NS}ListItem"), start=1):
        key = item.get("NumberOverride") or ""
        item_id = id_for(key, position)
        while item_id in taken:
            item_id += "-2"
        taken.add(item_id)
        lead, trailing, amendments = lead_and_trailing_text(item, commentaries, _is_list)
        if key:
            label = f"{parent_label}({key})"
        else:
            term = next((" ".join("".join(t.itertext()).split()) for t in item.iter(f"{NS}Term")), "")
            if not term:  # an entry the source leaves untagged: "\u201ccontrol\u201d, in subsection (1)(a), is ..."
                opening = _OPENING_TERM_RE.match(lead.lstrip())
                term = " ".join(opening.group(1).split()) if opening else ""
            label = f"{parent_label}, \u201c{term}\u201d" if term else f"{parent_label}, definition {first - 1 + position}"
        sub_points = []
        for nested in item:
            if _is_list(nested):
                sub_points.extend(
                    _list_item_points(
                        nested, commentaries, label,
                        lambda k, n, base=item_id: f"{base}-{k or 'n' + str(n)}",
                    )
                )
        points.append(
            Point(id=item_id, key=key, text=lead, label=label, sub_points=sub_points,
                  trailing_text=trailing, amendments=amendments,
                  status="repeal_pending" if _item_is_all_retained_repeal(item)
                  else "insertion_pending" if _item_is_all_pending_addition(item, commentaries) else "")
        )
    return points


def _child_points(para_children, commentaries, parent_id, parent_label, make_point) -> list[Point]:
    """The points of a provision, in source order: each nested provision (via
    `make_point`) and each item of a definition list."""
    points, definitions = [], 0
    for child in para_children:
        if child.tag.split("}")[-1] in LEVELS:
            points.append(make_point(child))
        elif is_definition_list(child):
            base = definitions
            points.extend(
                _list_item_points(
                    child, commentaries, parent_label,
                    lambda k, n, base=base: f"{parent_id}-def{base + n}",
                    first=base + 1,
                )
            )
            definitions += len(child.findall(f"{NS}ListItem"))
    # A term defined twice under one provision ("financial instrument" in section 131AB(1)) would give
    # both entries one label: both are numbered, by position, as an entry with no term is.
    entries = [p for p in points if p.id.startswith(f"{parent_id}-def")]
    counts = Counter(p.label for p in entries)
    for point in entries:
        if counts[point.label] > 1:
            old = point.label
            point.label = f"{old}, definition {point.id.rsplit('-def', 1)[1].split('-')[0]}"
            _relabel_sub_points(point, old)
    return points


def _parse_point(element, commentaries, parent_label) -> Point:
    """A lettered/roman sub-point (P3/P4/P5), recursing into deeper levels."""
    key = number_of(element)
    label = f"{parent_label}({key})" if key else parent_label
    container_tag = _para_container_tag(element)

    if container_tag is None:
        text, amendments = text_of(element, commentaries)
        return Point(id=element.get("id", ""), key=key, text=text, label=label,
                     amendments=merge_amendments(amendments, number_amendments(element, commentaries)),
                     status=provision_status(element, commentaries, text))

    para_children = _para_children(element, container_tag)
    lead, trailing, amendments = lead_and_trailing_text(para_children, commentaries, is_definition_list)
    trailing, amendments = _with_sibling_text(element, container_tag, commentaries, trailing, amendments)
    sub_points = _child_points(
        para_children, commentaries, element.get("id", ""), label,
        lambda c: _parse_point(c, commentaries, label),
    )

    return Point(
        id=element.get("id", ""),
        key=key,
        text=lead,
        label=label,
        sub_points=sub_points,
        trailing_text=trailing,
        amendments=merge_amendments(amendments, number_amendments(element, commentaries)),
        status=provision_status(element, commentaries, lead, bool(sub_points or trailing)),
    )


def _parse_paragraph(element, commentaries, article_label, ordinal) -> Paragraph:
    """A numbered subsection (P2)."""
    number = number_of(element)
    label = f"{article_label}({number})" if number else article_label
    container_tag = _para_container_tag(element)

    if container_tag is None:
        text, amendments = text_of(element, commentaries)
        return Paragraph(id=element.get("id", ""), number=number, ordinal=ordinal,
                         text=text, label=label,
                         amendments=merge_amendments(amendments, number_amendments(element, commentaries)),
                         status=provision_status(element, commentaries, text))

    para_children = _para_children(element, container_tag)
    lead, trailing, amendments = lead_and_trailing_text(para_children, commentaries, is_definition_list)
    trailing, amendments = _with_sibling_text(element, container_tag, commentaries, trailing, amendments)
    points = _child_points(
        para_children, commentaries, element.get("id", ""), label,
        lambda c: _parse_point(c, commentaries, label),
    )

    return Paragraph(
        id=element.get("id", ""),
        number=number,
        ordinal=ordinal,
        text=lead,
        label=label,
        points=points,
        trailing_text=trailing,
        amendments=merge_amendments(amendments, number_amendments(element, commentaries)),
        status=provision_status(element, commentaries, lead, bool(points or trailing)),
    )


_QUOTED_AMENDMENT_TAGS = (f"{NS}BlockAmendment", f"{NS}InlineAmendment")


def quoted_text_ids(root) -> frozenset:
    """Ids of own provisions whose OWN text quotes another instrument.

    A provision that says 'in section 34 of the Solicitors (Scotland) Act 1980,
    after subsection (1C), insert— <BlockAmendment>...' carries, inside its own
    text, the words it inserts into someone else's law. They are kept in the text
    (nothing is dropped) but are not this instrument speaking, so common.tagging
    must not read this instrument's defined terms into them: MLR Schedule 7 would
    otherwise tag 175 terms inside quoted text of other Acts. Nested provisions
    are not part of "own": each is judged by its own text.
    """
    found = set()
    for element in root.iter():
        if element.tag.split("}")[-1] not in LEVELS or not element.get("id"):
            continue
        for para in element:
            if not _PARA_TAG_RE.search(para.tag):
                continue
            for child in para:
                if child.tag.split("}")[-1] in LEVELS:
                    continue
                if child.tag in _QUOTED_AMENDMENT_TAGS or any(
                    True for tag in _QUOTED_AMENDMENT_TAGS for _ in child.iter(tag)
                ):
                    found.add(element.get("id"))
    return frozenset(found)


def parse_provision(element, commentaries, ordinal, title="", noun=None, reserved=frozenset(), status="") -> Article:
    """A top-level provision (P1) — a regulation, section or article.

    Its P1para may contain either numbered subsections (P2, the common case)
    or points directly (P3, when the provision is a single unnumbered
    sentence followed by a list). The latter is wrapped in one synthetic
    unnumbered Paragraph so consumers always find text at the same depth.
    """
    number = number_of(element)
    noun = noun or unit_noun(element)
    # Retained EU law prints the word in the number ("Article 6"); `number` is the bare "6".
    # The label keeps the printed form ("Article 6", capitalised, as UK practitioners cite it).
    printed = number
    if number.lower().startswith(noun + " "):
        number = number[len(noun) + 1:].strip()
    label = printed if printed.lower().startswith(noun + " ") else f"{noun} {number}" if number else noun
    container_tag = _para_container_tag(element)

    article = Article(
        type="article",
        number=number,
        ordinal=ordinal,
        id=element.get("id", ""),
        title=title,
        label=label,
        amendments=number_amendments(element, commentaries),
        status=provision_status(element, commentaries, inherited=status),
    )
    if container_tag is None:
        return article

    para_children = _para_children(element, container_tag)
    children = _child_provisions(para_children)
    subsections = [c for c in children if c.tag == f"{NS}P2"]

    if subsections:
        paragraphs = [
            _parse_paragraph(child, commentaries, label, index)
            for index, child in enumerate(subsections, start=1)
        ]
        _attach_stray_points(children, paragraphs, commentaries)
        paragraphs = _with_provision_text(element, para_children, paragraphs, label, commentaries, reserved)
        article.paragraphs = paragraphs
        return article

    # No numbered subsections: the provision's own text plus any points
    # hanging directly off it become one unnumbered paragraph.
    lead, trailing, amendments = lead_and_trailing_text(para_children, commentaries, is_definition_list)
    trailing, amendments = _with_sibling_text(element, container_tag, commentaries, trailing, amendments)
    points = _child_points(
        para_children, commentaries, element.get("id", ""), label,
        lambda c: _parse_point(c, commentaries, label),
    )
    article.paragraphs = [
        Paragraph(
            id=element.get("id", ""),
            number="",
            ordinal=1,
            text=lead,
            label=label,
            points=points,
            trailing_text=trailing,
            amendments=amendments,
            status=provision_status(element, commentaries, lead, bool(points or trailing)),
        )
    ]
    # A provision that is nothing but dot fill is repealed, whatever the markup
    # around it says (reg 22 carries no Status attribute, only an omission note).
    if not article.status and article.paragraphs[0].status == "repealed":
        article.status = "repealed"
    return article


def _with_provision_text(element, para_children, paragraphs, label, commentaries, reserved):
    """Interleave `paragraphs` (one per P2) with the provision's OWN text.

    A provision with numbered subsections can also carry text that is not part
    of any subsection: a lead-in, a closing sentence, a <Formula> or <Tabular>
    among them. The P2 path reads nothing but the P2s, so all of it was dropped
    (real: Companies Act 2006 section-790I's lead-in, EMR regulation-14's
    closing sentence). It belongs to the PROVISION, not to the subsection it
    happens to follow, so each run of it becomes its own unnumbered Paragraph
    in source position, labelled with the provision (a citation of subsection
    (1) must not quote words that are not part of subsection (1)). Its id is
    "<provision id>-text-<n>"; it has no source element of its own, so
    sources.uk.invariants checks each unit against the source text between the
    same two neighbouring subsections.
    """
    sequence = []  # ("p2", paragraph) | ("text", [elements])
    subsection_paragraphs = iter(paragraphs)
    for child in para_children:
        if child.tag == f"{NS}P2":
            sequence.append(("p2", next(subsection_paragraphs)))
        elif child.tag.split("}")[-1] in LEVELS:
            continue  # a mis-nested point, placed by _attach_stray_points
        elif sequence and sequence[-1][0] == "text":
            sequence[-1][1].append(child)
        else:
            sequence.append(("text", [child]))

    result, units = [], 0
    for kind, item in sequence:
        if kind == "p2":
            result.append(item)
            continue
        parts, found = [], []
        dropped = dropped_children(item)  # the pending view leaves some out (see amendments.pending_view)
        for child in item:
            text, amendments = text_of(child, commentaries)
            if text and id(child) not in dropped:
                parts.append(text)
            found.extend(amendments)
        if not parts:
            continue
        units += 1
        while f"{element.get('id', '')}-text-{units}" in reserved:
            units += 1  # never take an id the source document has
        result.append(
            Paragraph(id=f"{element.get('id', '')}-text-{units}", number="", ordinal=0,
                      text=" ".join(parts), label=label, amendments=found)
        )
    for ordinal, paragraph in enumerate(result, start=1):
        paragraph.ordinal = ordinal
    return result


def _attach_stray_points(children, paragraphs, commentaries):
    """Attach a non-P2 provision found as a direct sibling of the P2s
    (rather than properly nested inside one) to the paragraph for whichever
    P2 immediately precedes it — the position a reader would associate it
    with, and letter continuity confirms it: real (PSRs regulation 692/40,
    amendment-inserted paragraphs "(c)"/"(d)") sit between P2 "(2)"
    (containing points a, b) and P2 "(3)", and read as (a), (b), (c), (d)
    — one continuous list, not four. A stray before the first P2 attaches
    to that first paragraph instead, since there is no earlier one to own
    it.
    """
    index = 0
    for child in children:
        if child.tag == f"{NS}P2":
            index += 1
            continue
        target = paragraphs[max(index - 1, 0)]
        point = _parse_point(child, commentaries, target.label)
        # The source id of a mis-nested point has no paragraph level
        # (real: "regulation-40-c" for 40(2)(c)), so re-derive it from the
        # paragraph it was attached to. Descendants carry the old prefix.
        if point.key and not point.id.startswith(f"{target.id}-"):
            _reprefix_ids(point, point.id, f"{target.id}-{point.key}")
        target.points.append(point)


def _reprefix_ids(point, old, new):
    point.source_id = point.id
    point.id = new + point.id[len(old):]
    for sub in point.sub_points:
        if sub.id.startswith(old):
            _reprefix_ids(sub, old, new)


def parse_articles(root) -> list[Article]:
    """Every top-level provision in the document body, in document order.

    Walks Body rather than the whole document so schedules are not swept up
    here — those are parsed separately (Task 9).

    Deliberately does not use a recursive `.iter(f"{NS}P1")` to sweep up
    "any P1 not already claimed by a P1group": that finds quoted provisions
    buried inside a <BlockAmendment> too (they amend ANOTHER instrument, and
    emitting them would attribute another instrument's law to this one). A
    quoted provision never carries an `id`; every real provision always
    does, so that attribute is the guard, not tag name or nesting depth.
    """
    commentaries = build_commentary_index(root)
    reserved = source_ids(root)
    # Retained EU law (eur/ ids) has EUBody, not Body; the layout below it is the same.
    body = root.find(f".//{NS}Body")
    if body is None:
        body = root.find(f".//{NS}EUBody")
    if body is None:
        return []

    # Same content-loss shape schedules have (a bare <P> or similar sitting
    # alongside real provisions, invisible to every provision-shaped walker
    # here). A <Tabular> has nowhere to go (Article has no data_table field,
    # unlike Annex) so it still fails loud; anything else is prose, captured
    # via Article.trailing_text on the last article — same treatment as
    # ScheduleBody's stray-sibling case (see _stray_prose). A stray element
    # with no text at all (FSMA 2000's 792 <CommentaryRef> footnote markers,
    # 0 chars each) cannot lose content, so it's skipped rather than
    # captured or raised on.
    stray = _stray_children(body)
    tabular_stray = [e for e in stray if e.tag.split("}")[-1] == "Tabular"]
    if tabular_stray:
        located = ", ".join(
            f"<{element.tag.split('}')[-1]}> under "
            f"{_nearest_id_ancestor(body, element) or '(no id-bearing ancestor)'}"
            for element in tabular_stray
        )
        raise NotImplementedError(
            f"Body has {len(tabular_stray)} stray <Tabular>(s) with no "
            f"schema field to hold them — parse_articles would silently "
            f"drop them: {located}"
        )

    articles = []
    grouped_ids = set()
    for group in body.iter(f"{NS}P1group"):
        title = _title_text(group.find(f"{NS}Title"))
        for provision in group.findall(f"{NS}P1"):
            if not _is_own_provision(provision):
                continue  # a BlockAmendment's quoted P1 — expected, not this instrument's law
            grouped_ids.add(id(provision))
            articles.append(
                parse_provision(
                    provision, commentaries, len(articles) + 1, title=title, reserved=reserved,
                    status=_CLML_STATUS.get((group.get("Status") or "").lower(), ""),
                )
            )

    # Provisions not wrapped in a P1group (rare in a body, normal in
    # schedules) would otherwise be dropped silently. Still id-gated: a
    # BlockAmendment's quoted P1 is also "not wrapped in a P1group" and must
    # not be picked up here either.
    for provision in body.iter(f"{NS}P1"):
        if id(provision) in grouped_ids or not _is_own_provision(provision):
            continue  # already emitted, or a BlockAmendment's quoted P1 — expected either way
        articles.append(parse_provision(provision, commentaries, len(articles) + 1, reserved=reserved))

    _attach_stray_body_prose(body, stray, articles, commentaries)

    return articles


def _attach_stray_body_prose(body, stray, articles, commentaries):
    """Attach each stray element's text (if any) to the article whose
    provision most closely precedes it in document order — e.g. a repealed
    Part's ". . ." placeholder sitting beside real P1s in the same Part
    (FSMA 2000). `body.iter()` walks in document order, so a
    single pass tracking "most recently seen own-provision id" and matching
    it against `stray` by identity places each stray correctly without
    reconstructing Part boundaries.
    """
    by_id = {a.id: a for a in articles}
    stray_ids = {id(element) for element in stray}
    current_id = None
    pending = []
    for element in body.iter():
        if element.tag == f"{NS}P1" and _is_own_provision(element):
            current_id = element.get("id")
        elif id(element) in stray_ids:
            text, amendments = text_of(element, commentaries)
            if text:
                pending.append((current_id, text, amendments))

    for article_id, text, amendments in pending:
        target = by_id.get(article_id) or (articles[0] if articles else None)
        if target is None:
            raise NotImplementedError(
                f"Body has stray prose ({text!r}) but no article to attach "
                f"it to as trailing_text"
            )
        target.trailing_text = f"{target.trailing_text} {text}".strip()
        target.amendments.extend(amendments)


def _schedule_number(schedule) -> tuple[str, str]:
    """(printed alphanumeric number, printed label) for a schedule.

    UK schedules are arabic ("SCHEDULE 1"), unlike EU annexes which are
    roman. A document with a single unnumbered schedule prints just
    "SCHEDULE"; that becomes number "1" with the label "Schedule". An
    amendment-inserted schedule prints "SCHEDULE 3A" or "SCHEDULE A1" (real:
    PSRs schedule-3A; Companies Act 2006 schedule-1A; DPA 2018 schedule-A1)
    — `number` keeps the full alphanumeric form verbatim so it isn't
    confused with "Schedule 3"/"Schedule 1", the same reasoning as
    Article.number/Paragraph.number. A digit-only regex here used to keep
    just the leading digits of "3A" and drop the letter entirely of "A1"
    (matching only the "1"), silently colliding distinct schedules onto the
    same number — confirmed real on ukpga/2018/12, where "Schedule A1" and
    "Schedule 1" both came out as number "1".
    """
    printed = _text(schedule.find(f"{NS}Number"))
    match = re.search(r"\d+[A-Z]*|[A-Z]+\d+", printed)
    if match:
        return match.group(), f"Schedule {match.group()}"
    return "1", "Schedule"


def _part_label(printed_number: str) -> str:
    """"PART II" -> "Part II": capitalise the word, keep the numeral as printed
    (str.title() would give "Part Ii" and "Part 3a")."""
    word, _, rest = printed_number.partition(" ")
    return f"{word.capitalize()} {rest}" if rest else word.capitalize()


def _chapter_label(chapter) -> str:
    """"Chapter 2": from the printed number, else from the source id
    (`...-chapter-2`) when the Chapter has only a title such as "(B) EUROPE"."""
    number = _text(chapter.find(f"{NS}Number"))
    if number:
        return _part_label(number)
    found = re.search(r"chapter-(\w+)$", chapter.get("id") or "")
    return f"Chapter {found.group(1)}" if found else ""


def _schedule_items(container, commentaries, part_label, scope_id, reserved):
    """Schedule paragraphs (top-level P1s) as Points, however deeply the
    real document nests them.

    Real schedules mix three shapes for wrapping a paragraph: bare, inside
    a P1group (like the body), and inside a Pblock (e.g. PSRs schedule-3).
    A direct-children-only walk finds the first two but silently drops the
    third. `.iter()` finds all three, and is still safe against
    BlockAmendment's quoted, id-less P1s (confirmed
    real: the PSRs' 19 quoted schedule paragraphs sit inside a real
    paragraph's own text, not as a Part/ScheduleBody-level P1, so the id
    guard is what actually excludes them, not the walk depth).
    """
    # One document-order pass: a P1 is emitted the same way whether or not a
    # P1group wraps it, so grouping must not decide the order (grouped-first
    # put e.g. uksi/2017/692 Schedule 3A's ungrouped 9A and 17-22 last).
    group_status = {  # a P1group's Status applies to the paragraphs inside it
        id(provision): _CLML_STATUS.get((group.get("Status") or "").lower(), "")
        for group in container.iter(f"{NS}P1group")
        for provision in group.findall(f"{NS}P1")
    }
    # A Part split into Chapters restarts its paragraph numbers in each, so the
    # Chapter is part of the citation ("Schedule 2, Part 1, Chapter 2, paragraph 1").
    chapter_of = {
        id(provision): label
        for chapter in container.iter(f"{NS}Chapter")
        if (label := _chapter_label(chapter))
        for provision in chapter.iter(f"{NS}P1")
    }
    def prefix(provision):
        return f"{part_label}, {chapter_of[id(provision)]}" if id(provision) in chapter_of else part_label

    # Two crossheadings of one Part can each number their paragraphs from 1 (Terrorism Act 2000 Schedule 9
    # Part I: the offences, then "Notes"). Where distinct paragraphs would otherwise share a citation, the
    # crossheading's title is part of it ("Schedule 9, Part I, “Notes”, paragraph 1"); a paragraph that
    # shares no citation keeps the plain form, so no label that was unique changes.
    crossheading_of = {
        id(provision): heading
        for block in container.iter(f"{NS}Pblock")
        if (heading := _text(block.find(f"{NS}Title")))
        for provision in block.iter(f"{NS}P1")
    }
    carriers: dict[tuple[str, str], set[str]] = {}
    for provision in container.iter(f"{NS}P1"):
        if provision.get("id") and number_of(provision):
            carriers.setdefault((prefix(provision), number_of(provision)), set()).add(provision.get("id"))

    def scoped_prefix(provision):
        if len(carriers.get((prefix(provision), number_of(provision)), ())) > 1 and id(provision) in crossheading_of:
            return f"{prefix(provision)}, “{crossheading_of[id(provision)]}”"
        return prefix(provision)

    # A repealed paragraph can lose its printed number (ukpga/2002/29 Schedule 1: every <Pnumber> holds only
    # the repeal note). Where two or more in one container have none, the number in the publisher's id
    # ("schedule-1-paragraph-3") names each, so they are not all cited as the schedule itself. `key` stays empty.
    unnumbered = [p for p in container.iter(f"{NS}P1") if p.get("id") and not number_of(p)]

    def id_number(provision):
        found = re.search(r"-paragraph-(\w+)$", provision.get("id") or "") if len(unnumbered) > 1 else None
        return found.group(1) if found and not number_of(provision) else ""

    found = [  # (source element, Point), in source order
        (provision, _schedule_item(
            provision, commentaries, scoped_prefix(provision), group_status.get(id(provision), ""), id_number(provision)
        ))
        for provision in container.iter(f"{NS}P1")
        if provision.get("id")
    ]

    # P1s and wrappers can be mixed in one Part. Each wrapper is put before
    # the first P1 that follows it in the source, else at the end.
    position = {id(element): index for index, element in enumerate(container.iter())}
    generated = set()
    wrappers = list(provision_wrappers(container))
    for index, wrapper in enumerate(wrappers, start=1):
        number = index
        while f"{scope_id}-wrapper{number}" in reserved | generated:
            number += 1  # never take an id the source document has
        fallback = f"{scope_id}-wrapper{number}"
        generated.add(fallback)
        # An unnumbered wrapper is cited as its Part; several in one Part are told apart by position.
        wrapper_label = f"{part_label}, item {index}" if len(wrappers) > 1 else part_label
        point = _schedule_wrapper(wrapper, commentaries, wrapper_label, fallback)
        at = next(
            (i for i, (element, _) in enumerate(found) if position[id(element)] > position[id(wrapper)]),
            len(found),
        )
        found.insert(at, (wrapper, point))
    return [point for _, point in found]


def provision_wrappers(container):
    """Bare <P> provision wrappers under `container`, through structural wrappers."""
    for child in container:
        if is_provision_wrapper(child):
            yield child
        elif child.tag.split("}")[-1] in _STRUCTURAL_WRAPPERS:
            yield from provision_wrappers(child)


def _schedule_wrapper(wrapper, commentaries, part_label, fallback_id) -> Point:
    """A bare <P> holding a lead-in and own P2..P5 provisions, as one Point
    (id = the wrapper's own id, or `fallback_id` when the source gave it none,
    so no emitted unit is anonymous) whose sub_points are those provisions."""
    lead, trailing, amendments = lead_and_trailing_text(wrapper, commentaries)
    return Point(
        id=wrapper.get("id") or fallback_id,
        key="",
        text=lead,
        label=part_label,
        sub_points=[
            _parse_point(c, commentaries, part_label)
            for c in _child_provisions(wrapper)
            if _is_own_provision(c)
        ],
        trailing_text=trailing,
        amendments=amendments,
    )


def _schedule_item(provision, commentaries, part_label, status="", id_number="") -> Point:
    key = number_of(provision)
    label = f"{part_label}, paragraph {key or id_number}" if key or id_number else part_label
    point = _parse_point(provision, commentaries, part_label)
    point.status = point.status or status
    # _parse_point labels sub-points as "(a)" hanging off the parent;
    # a schedule paragraph is cited "paragraph 1", not "(1)", so the
    # label is rewritten here and pushed back down to its children.
    old = point.label
    point.label = label
    _relabel_sub_points(point, old)
    return point


def _relabel_sub_points(point, old_label):
    """Swap the parent's old label prefix for its new one on every descendant.
    The prefix is replaced, not rebuilt from `key`, so an unnumbered item (a
    definition list entry, labelled by its term) keeps the label it was given."""
    for sub in point.sub_points:
        old_sub = sub.label
        sub.label = point.label + old_sub[len(old_label):]
        _relabel_sub_points(sub, old_sub)


def _table_rows(tabular, commentaries):
    """Rows of cell text for a literal <Tabular> data table.

    CLML's inner <table> is XHTML, but real documents disagree on whether
    its elements carry an explicit `xhtml:` prefix or sit under a bare
    default `xmlns` — both resolve to the same namespace URI, so matching
    on local name only (not the `{NS}` wildcard used elsewhere in this
    module, which is CLML's own namespace) is what makes this work on both
    shapes. Header cells (`th`) are kept, unlike the EU parser's
    th-dropping convention: a UK schedule's table usually has no lead-in
    prose besides the header row itself (e.g. "Extent of revocation"), so
    dropping it would lose real content, not boilerplate.
    """
    rows = []
    for element in tabular.iter():
        if element.tag.split("}")[-1] != "tr":
            continue
        cells = [c for c in element if c.tag.split("}")[-1] in ("td", "th")]
        if cells:
            rows.append([text_of(cell, commentaries)[0] for cell in cells])
    return rows


# Containers that exist purely to group provisions and/or other such
# containers — recursed through (never treated as content themselves) when
# looking for stray content below.
_STRUCTURAL_WRAPPERS = {"Part", "Chapter", "Pblock", "P1group", "PsubBlock"}

# Elements that are metadata/headers, not content, at container level —
# never treated as stray. Provisions (P1..P5) are excluded too: their own
# text is collected by the provision walker, not here.
_KNOWN_NON_STRAY = {
    "Title", "Number", "Reference", "TitleBlock",
    "ScheduleBody", "Schedule", "SignedSection", "Pnumber",
    # A footnote-style amendment-annotation pointer, not content — carries no
    # text by design, so it can never cause the loss the guard exists to
    # prevent (FSMA 2000: 792 of these at Body level, 0 chars total).
    "CommentaryRef",
} | set(LEVELS)


def is_provision_wrapper(element) -> bool:
    """A bare <P> whose direct children include own (id-bearing) P2..P5
    provisions, e.g. a Schedule Part's lead-in sentence followed by lettered
    P3 paragraphs with no P1 around them (uksi/2005/1529 Schedule 3).
    _schedule_items emits these as Points, so the stray scan must skip them
    or their text is collected twice."""
    if element.tag != f"{NS}P":
        return False
    own = [c for c in _child_provisions(element) if _is_own_provision(c)]
    # P1s are already emitted by _schedule_items' own P1 walk.
    return bool(own) and all(c.tag != f"{NS}P1" for c in own)


def _stray_children(container, skip_wrappers=(), skip_provision_wrappers=False):
    """Children of `container` — recursing through structural wrappers —
    that are neither a provision, a known structural/metadata element, nor
    already handled some other way.

    This is the general form of "a Tabular the provision-shaped walkers
    can't see": real documents also have a bare <P> wrapping a list with no
    provision markup at all (the Money Laundering Regulations' Schedule 1,
    "Professional Bodies" — 799 characters, the schedule's entire content),
    and a lead-in <P><Text> sentence sitting alongside real P1 paragraphs
    (MLR Schedule 3AZA). Neither is a Tabular, so a Tabular-specific catch
    misses both; matching "not a provision, not known structure" instead
    catches any such shape without a third special case for the next one.

    `skip_wrappers` names structural wrappers to skip ENTIRELY (not treated
    as stray, not recursed into) — used when a caller has already scanned
    those wrappers itself and would otherwise double-collect their content.
    Real: `Part` when scanning ScheduleBody after already scanning each of
    its Part children individually (see parse_annexes).
    """
    strays = []
    for child in container:
        local = child.tag.split("}")[-1]
        if local in skip_wrappers:
            continue
        if local in _KNOWN_NON_STRAY:
            continue
        if skip_provision_wrappers and is_provision_wrapper(child):
            continue
        if local in _STRUCTURAL_WRAPPERS:
            strays.extend(_stray_children(child, skip_wrappers, skip_provision_wrappers))
            continue
        strays.append(child)
    return strays


def _nearest_id_ancestor(root, target):
    """The `id` of the nearest ancestor of `target` within `root` that has
    one, or None. Only ever called on the rare failure path (an unhandled
    stray element), so building a full parent map there — rather than
    threading ancestry through every _stray_children call — costs nothing
    that matters and keeps the hot path simple.
    """
    parent_map = {child: parent for parent in root.iter() for child in parent}
    node = target
    while node in parent_map:
        node = parent_map[node]
        if node.get("id"):
            return node.get("id")
    return None


def _direct_tabular_rows(container, commentaries, skip_wrappers=()):
    """Rows from any stray <Tabular> reachable from `container` (a
    ScheduleBody or a Part) — kept as a literal data table, never folded
    into prose (see _stray_prose)."""
    rows = []
    for child in _stray_children(container, skip_wrappers, skip_provision_wrappers=True):
        if child.tag.split("}")[-1] == "Tabular":
            rows.extend(_table_rows(child, commentaries))
    return rows


def _stray_prose(container, commentaries, skip_wrappers=()):
    """Text and amendments from `container`'s stray children that are NOT
    a <Tabular> — a bare <P> list, a lead-in sentence, or anything else no
    provision-shaped walker would ever look at. Routed through text_of like
    all other text, so amendment markup inside is handled identically to
    any other schedule content. The natural home for this is
    AnnexPart.trailing_text, which already exists for prose that isn't a
    part header or inside an item table (documented there for the EU side's
    lead-in/closing-sentence case; this is the same shape).
    """
    parts, amendments = [], []
    for child in _stray_children(container, skip_wrappers, skip_provision_wrappers=True):
        if child.tag.split("}")[-1] == "Tabular":
            continue
        text, found = text_of(child, commentaries)
        if text:
            parts.append(text)
        amendments.extend(found)
    return " ".join(parts), amendments


def parse_annexes(root) -> list[Annex]:
    """UK schedules, mapped onto the shared Annex shape.

    Schedule -> Annex, Schedule Part -> AnnexPart, schedule paragraph ->
    Point. A schedule with no Parts gets one untitled AnnexPart holding its
    paragraphs, so consumers always find items at the same depth. A literal
    data table with no enclosing paragraph (ScheduleBody- or Part-level)
    goes to Annex.data_table — the same field the EU parser uses for a
    literal annex table, and AnnexPart has no equivalent field to add one
    for without a schema change, which this task doesn't warrant for a
    single real document shape.
    """
    commentaries = build_commentary_index(root)
    reserved = source_ids(root)
    annexes = []

    for schedule in root.iter(f"{NS}Schedule"):
        if not _is_own_provision(schedule):
            continue  # a BlockAmendment's quoted Schedule — another instrument's text
        number, printed = _schedule_number(schedule)
        title_block = schedule.find(f"{NS}TitleBlock")
        title = _text(title_block.find(f"{NS}Title")) if title_block is not None else ""
        if not title:
            title = _text(schedule.find(f"{NS}Title"))

        body = schedule.find(f"{NS}ScheduleBody")
        parts = []
        data_table = []
        if body is not None:
            part_elements = body.findall(f"{NS}Part")
            if part_elements:
                for part in part_elements:
                    part_title = _text(part.find(f"{NS}Title"))
                    part_number = _text(part.find(f"{NS}Number"))
                    label = f"{printed}, {_part_label(part_number)}" if part_number else printed
                    trailing_text, part_amendments = _stray_prose(part, commentaries)
                    parts.append(
                        AnnexPart(
                            title=part_title or None,
                            label=label,
                            items=_schedule_items(part, commentaries, label, part.get("id") or schedule.get("id"), reserved),
                            trailing_text=trailing_text,
                            amendments=part_amendments,
                        )
                    )
                    data_table.extend(_direct_tabular_rows(part, commentaries))

                # A stray child can sit as a SIBLING of the real Part
                # elements, directly under ScheduleBody, rather than inside
                # one — invisible to the per-Part scan above since it was
                # never a child of any `part`. Not exercised by any cached
                # document, but the MLR Schedule 1 bug was "no cached
                # document exercises this" too; not repeating that reasoning.
                # `skip_wrappers={"Part"}` stops this from re-walking the
                # Parts already scanned individually above.
                sibling_trailing, sibling_amendments = _stray_prose(
                    body, commentaries, skip_wrappers={"Part"}
                )
                if sibling_trailing:
                    parts.append(
                        AnnexPart(
                            title=None,
                            label=printed,
                            trailing_text=sibling_trailing,
                            amendments=sibling_amendments,
                        )
                    )
                data_table.extend(
                    _direct_tabular_rows(body, commentaries, skip_wrappers={"Part"})
                )
            else:
                trailing_text, part_amendments = _stray_prose(body, commentaries)
                parts.append(
                    AnnexPart(
                        title=None,
                        label=printed,
                        items=_schedule_items(body, commentaries, printed, schedule.get("id"), reserved),
                        trailing_text=trailing_text,
                        amendments=part_amendments,
                    )
                )
                data_table.extend(_direct_tabular_rows(body, commentaries))

        number_notes = number_amendments(schedule, commentaries)
        if number_notes and parts:  # Annex has no amendments field: the note rides on its first part
            parts[0].amendments = merge_amendments(parts[0].amendments, number_notes)
        annexes.append(
            Annex(
                type="annex",
                roman=None,
                number=number,
                id=schedule.get("id", ""),
                title=title,
                label=printed,
                parts=parts,
                data_table=data_table or None,
                status=_CLML_STATUS.get((schedule.get("Status") or "").lower(), ""),
            )
        )

    return annexes
