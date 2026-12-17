"""Extract a UK instrument's defined-terms glossary from CLML <Term> markup.

Far simpler than the EU equivalent: EUR-Lex requires finding the Definitions
article and regex-mining quoted terms out of its prose, whereas CLML marks
each definition site explicitly:

    <ListItem><Para><Text>
      "<Term id="term-agent">agent</Term>" means a person who acts...
    </Text></Para></ListItem>

Three things this does NOT get for free, all verified against real documents:

1. Usages are not marked. Zero <Term> elements carry a Ref attribute, so
   finding where a term is *used* still needs common.tagging's string
   matching, exactly as on the EU side.
2. Not every <Term> has an id — 56 of the PSRs' 165 do not, mostly ones
   inserted by later amendments. Requiring an id would silently drop a
   third of the glossary, so an id is synthesised from the term text in the
   same slug form the source uses.
3. A <Term> inside a <BlockAmendment>, <ExplanatoryNotes>, or a footnote
   <Commentary> is not a definition of THIS instrument's law and must be
   excluded (see _is_own_definition_site). And deduplicating purely by
   id/slug is wrong: the Money Laundering Regulations redefine some terms
   per-Part with genuinely different meanings, so an id collision is only a
   true duplicate when the definition TEXT also matches — otherwise it is a
   distinct definition site that needs its id disambiguated, not dropped.
4. Many MLR definitions are inline prose with no enclosing <ListItem> at
   all (see definition_body) — falling through straight to the Term's own
   text there would silently turn 41% of that document's glossary entries
   into "term means term", so the fallback climbs to the enclosing
   provision instead, and only gives up (loudly, via a warning) if even
   that doesn't exist.
"""

import re
import warnings

from common.schema import Definition
from sources.uk.amendments import build_commentary_index, text_of

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"

_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")

# Provision levels a Term's body can fall back to — see definition_body.
_PROVISION_TAGS = {f"{NS}{level}" for level in ("P1", "P2", "P3", "P4", "P5")}


def _slug(term: str) -> str:
    """Synthesise a term id in the same form legislation.gov.uk uses."""
    return "term-" + _SLUG_STRIP_RE.sub("-", term.lower()).strip("-")


def _ancestor(element, parents):
    """Walk upward from `element` via the parent map, itself excluded."""
    node = parents.get(id(element))
    while node is not None:
        yield node
        node = parents.get(id(node))


# Ancestor tags that mean a Term is NOT this instrument's own defined term:
# BlockAmendment quotes/inserts text into ANOTHER instrument (the same
# discriminator sources.uk.clml uses for provisions); ExplanatoryNotes is
# explicitly not part of the law (sources.uk.clml.parse_explanatory_notes);
# Commentary is a footnote annotating the text, not the text itself — real:
# uksi-2017-752 has a footnote reading '"specified" means specified in an
# order made by the Treasury' quoting another Act's section, which is not a
# definition of THIS instrument. Found via the loud fallback warning below
# firing on Terms with no enclosing ListItem/provision — both regions sit
# outside Body/Schedule entirely, so no provision ancestor exists for them.
_NON_LAW_TAGS = {f"{NS}{tag}" for tag in ("BlockAmendment", "ExplanatoryNotes", "Commentary")}


def _is_own_definition_site(term_element, parents) -> bool:
    """False for a Term quoted/inserted into another instrument, or sitting
    in explanatory notes or a footnote commentary rather than the law."""
    return not any(node.tag in _NON_LAW_TAGS for node in _ancestor(term_element, parents))


# A drafting LABEL is a name given to a thing for use within one clause, e.g.
# 'An authorised person (“A”) must ...', 'the amounts (“X1” and “X2”)',
# 'the amount referred to as “V”'. CLML marks these with <Term> exactly as it
# marks a real definition, but they define nothing and are not law-wide terms.
# Left in, they make the glossary contain ~27 "A"s (FSMA 2000) and make
# common.tagging tag every "a" in the Act. Rule (is_placeholder_label):
#   1. Term text is one capital letter plus optional digits/prime (A, B, X1,
#      R2, P′), and is not followed by definitional wording; or
#   2. Term text is 2-3 capitals (CL, BC, UA) written as a parenthesised
#      quoted label — preceded by (“ (or by “ after another label's ” and “)
#      and followed by ”) — again with no definitional wording. Abbreviations
#      such as “VCT”, “PEP”, “ICTA” appear as `“X” means ...`, not in
#      parentheses, so are kept.
_LABEL_SINGLE_RE = re.compile(r"[A-Z]\d*['′]?")
_LABEL_CAPS_RE = re.compile(r"[A-Z]{2,3}\d*")
_OPEN_PAREN_QUOTE_RE = re.compile(r"\(\s*[“\"‘]\s*$|[”\"’]\s*(?:and|or|,)\s*[“\"‘]\s*$")
_CLOSE_PAREN_QUOTE_RE = re.compile(r"^\s*[”\"’]\s*(?:\)|(?:and|or|,)\s*[“\"‘])")
_DEFINITIONAL_RE = re.compile(
    r"^\s*[”\"’]?\s*,?\s*(?:means|mean|has the meaning|have the meaning|have the same meaning|"
    r"has the same meaning|includes|include|is defined|are defined)\b",
    re.IGNORECASE,
)


def is_placeholder_label(term_element, parents) -> bool:
    """True for a drafting label such as (“A”), (“X1”), (“CL”): see above."""
    term = " ".join("".join(term_element.itertext()).split())
    single = bool(_LABEL_SINGLE_RE.fullmatch(term))
    if not single and not _LABEL_CAPS_RE.fullmatch(term):
        return False
    tail = term_element.tail or ""
    if _DEFINITIONAL_RE.match(tail):
        return False
    if single:
        return True
    parent = parents.get(id(term_element))
    if parent is None:
        return False
    siblings = list(parent)
    i = next(k for k, c in enumerate(siblings) if c is term_element)
    prev = (parent.text if i == 0 else siblings[i - 1].tail) or ""
    return bool(_OPEN_PAREN_QUOTE_RE.search(prev) and _CLOSE_PAREN_QUOTE_RE.match(tail))


def _enclosing_id(term_element, parents):
    """The nearest ancestor id — normally the enclosing regulation/section/
    schedule-paragraph — used to disambiguate a term id that collides with
    an unrelated, differently-worded definition elsewhere in the document.
    """
    for node in _ancestor(term_element, parents):
        node_id = node.get("id")
        if node_id:
            return node_id
    return None


_NON_WORD_RE = re.compile(r"[\W_]+")


def is_real_definition(text, term) -> bool:
    """False for text that cannot define anything: empty, punctuation only
    (a repealed provision's ". . ."), or just the term itself. Real: FSMA 2000
    Schedule 20 paragraph 4(2) lists "investor"; as a name in an amending
    instruction, and section 102C (repealed) is nothing but dots."""
    return _NON_WORD_RE.sub(" ", text).strip().lower() not in ("", _NON_WORD_RE.sub(" ", term).strip().lower())


def definition_body(term_element, parents, commentaries) -> str | None:
    """The full text of the definition this Term introduces.

    Four-level fallback, checked against real MLR documents where many
    definitions are inline prose with no enclosing <ListItem> at all:

    1. The enclosing <ListItem> (the PSR reg 2(1) "Definition" list shape) —
       keeps a lettered-list definition's limbs, which ARE the definition,
       not commentary on it.
    2. Failing that, the nearest enclosing provision (P1..P5). A bare
       enclosing <Text> is NOT enough here: real MLR definitions read
       "...beneficial owner", in relation to a body corporate..., means—"
       with the actual substance in lettered limbs that are siblings of
       that <Text>, inside the same provision — so only climbing to the
       provision (not stopping at Text) captures the whole definition.
    3. A Term in a heading (ITA 2007 s.489 "'The applicable period' in
       relation to shares", s.1026 "Meaning of 'non-qualifying income'")
       names what the whole section defines, and sits in a <Title> beside
       the provision rather than inside it, so neither of the above applies:
       the definition is the rest of the heading's group.
    4. If none exists there is nothing to quote and this returns None. It
       never falls back to the term's own text: a definition that is just its
       own term is not a definition. The caller decides whether the text it
       got is real (is_real_definition).
    """
    for node in _ancestor(term_element, parents):
        if node.tag == f"{NS}ListItem":
            text, _ = text_of(node, commentaries)
            return text
    for node in _ancestor(term_element, parents):
        if node.tag in _PROVISION_TAGS:
            text, _ = text_of(node, commentaries)
            return text
        if node.tag == f"{NS}Title" and id(node) in parents:
            group = parents[id(node)]
            text = " ".join(
                t for t in (text_of(c, commentaries)[0] for c in group if c is not node) if t
            )
            if text:
                return text
    return None


def extract_definitions(root, skipped: list | None = None) -> list[Definition]:
    """Every defined term of THIS instrument, in document order.

    Excludes Terms quoted inside a BlockAmendment (another instrument's
    definitions). Deduplicates only genuine exact repeats of the same
    definition (same id/slug AND same text); an id collision with different
    text is a scoped redefinition and is kept, with its id disambiguated by
    the enclosing provision's id.

    Placeholder drafting labels (is_placeholder_label) are excluded; if
    `skipped` is a list, each excluded term's text is appended to it so the
    exclusion is counted rather than silent.
    """
    commentaries = build_commentary_index(root)
    parents = {id(child): parent for parent in root.iter() for child in parent}

    definitions = []
    used: dict[str, str] = {}  # citation_id -> the definition text stored under it

    for term_element in root.iter(f"{NS}Term"):
        if not _is_own_definition_site(term_element, parents):
            continue
        term = " ".join("".join(term_element.itertext()).split())
        if not term:
            continue
        if is_placeholder_label(term_element, parents):
            if skipped is not None:
                skipped.append(term)
            continue

        body = definition_body(term_element, parents, commentaries)
        if body is None:
            warnings.warn(
                f"No enclosing ListItem, provision or heading group found for "
                f"<Term id={term_element.get('id')!r}>; not emitted as a definition.",
                stacklevel=2,
            )
            continue
        if not is_real_definition(body, term):
            continue  # a mention (a name in an amending list, a repealed section), not a definition
        base_id = term_element.get("id") or _slug(term)

        citation_id = base_id
        if citation_id in used:
            if used[citation_id] == body:
                continue  # exact repeat of the same definition — collapse
            provision_id = _enclosing_id(term_element, parents) or "site"
            candidate = f"{base_id}-{provision_id}"
            suffix = 2
            while candidate in used and used[candidate] != body:
                candidate = f"{base_id}-{provision_id}-{suffix}"
                suffix += 1
            if candidate in used and used[candidate] == body:
                continue  # exact repeat under the disambiguated id too
            citation_id = candidate

        used[citation_id] = body
        definitions.append(
            Definition(term=term, aliases=[], text=body, citation_id=citation_id)
        )

    return definitions
