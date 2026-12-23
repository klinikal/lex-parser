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
from sources.uk.amendments import build_commentary_index, strip_pending_marks, text_of
from sources.uk.scope import ScopeResolver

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
# InlineAmendment is BlockAmendment's in-sentence form: words quoted into
# ANOTHER instrument ('after "investment company" insert "... (“the relevant
# date”)"', MLR Schedule 7 para 18(b)), which is an instruction, not a definition.
_NON_LAW_TAGS = {
    f"{NS}{tag}" for tag in ("BlockAmendment", "InlineAmendment", "ExplanatoryNotes", "Commentary")
}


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

    Fallback chain, checked against real MLR documents where many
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
    4. A bare <P> or <Para> ancestor, when none of the above applies.
    5. If none exists there is nothing to quote and this returns None. It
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
    # 4. A bare <P> or <Para>, the last resort: a schedule paragraph with no P1..P5
    #    or list around it (RAO Schedule 2 Part 4, "investment advice"), or the
    #    enacting words of a statutory instrument ("the Act"). Only reached when
    #    nothing above applies, so no definition changes meaning.
    for node in _ancestor(term_element, parents):
        if node.tag in (f"{NS}P", f"{NS}Para"):
            text, _ = text_of(node, commentaries)
            return text
    return None


# A defined term the source did NOT mark with <Term>: amendment-inserted
# definitions are often plain quoted text, '“money” means—', 'a “type A trust”
# is a UK trust ...', 'In paragraph (4) “land” includes ...'. Recognised only
# where a quoted expression is directly followed by a definitional verb.
_UNMARKED_RE = re.compile(
    r"[“‘]([^“”‘’]{2,80})[”’]\s*(?:\([^)]{0,60}\)\s*)?,?\s*"
    r"(?:means|mean|is|are|includes|include|has the meaning|have the meaning|"
    r"has the same meaning|have the same meaning)\b"
)
_ACRONYM_RE = re.compile(r"[A-Z]{2,6}")


def _acronym_aliases(term: str) -> list[str]:
    """`the FCA` is also looked up (and tagged) as `FCA`; likewise `the NCA`."""
    for article in ("the ", "The "):
        if term.startswith(article) and _ACRONYM_RE.fullmatch(term[len(article):]):
            return [term[len(article):]]
    return []


def _trailing_text_body(term_element, parents, commentaries):
    """A Term in the closing words after a list or sub-provisions
    ('... (a) high risk; (b) ...; and for these purposes, “risk” refers to ...')
    is defined by those closing words, not by the list above them."""
    for node in _ancestor(term_element, parents):
        if node.tag == f"{NS}ListItem" or node.tag in _PROVISION_TAGS:
            return None
        if node.tag == f"{NS}Text":
            container = parents.get(id(node))
            if container is None:
                return None
            siblings = list(container)
            before = siblings[: next(k for k, c in enumerate(siblings) if c is node)]
            if any(c.tag in _PROVISION_TAGS or c.tag.endswith("List") for c in before):
                return text_of(node, commentaries)[0]
            return None
    return None


def extract_definitions(
    root, skipped: list | None = None, scopes: dict | None = None, unextracted: list | None = None
) -> list[Definition]:
    """Every defined term of THIS instrument, in document order.

    Excludes Terms quoted inside a BlockAmendment or InlineAmendment (another
    instrument's definitions). Deduplicates only genuine exact repeats of the
    same definition (same id/slug AND same text); an id collision with
    different text is a scoped redefinition and is kept, with its id
    disambiguated by the enclosing provision's id.

    Placeholder drafting labels (is_placeholder_label) are excluded; if
    `skipped` is a list, each excluded term's text is appended to it so the
    exclusion is counted rather than silent.

    If `scopes` is a dict it is filled with `citation_id -> ids of the
    provisions the definition is restricted to` for every definition whose own
    wording restricts it (see sources.uk.scope); an absent id is instrument-wide.

    If `unextracted` is a list, every own <Term> for which no definition body
    could be found is appended to it as {"term", "id"}: the term is then absent
    from the glossary, and the caller reports that on the document (to_json
    serves it as `unextracted_definitions`) instead of leaving a Python warning.
    Definitions marked up without a <Term> are found too (_UNMARKED_RE).
    """
    commentaries = build_commentary_index(root)
    parents = {id(child): parent for parent in root.iter() for child in parent}
    resolver = ScopeResolver(root, parents, commentaries)

    definitions = []
    used: dict[str, str] = {}  # citation_id -> the definition text stored under it

    def add(term, body, base_id, element, scope):
        citation_id = base_id
        if citation_id in used:
            if used[citation_id] == body:
                return  # exact repeat of the same definition — collapse
            provision_id = _enclosing_id(element, parents) or "site"
            candidate = f"{base_id}-{provision_id}"
            suffix = 2
            while candidate in used and used[candidate] != body:
                candidate = f"{base_id}-{provision_id}-{suffix}"
                suffix += 1
            if candidate in used and used[candidate] == body:
                return  # exact repeat under the disambiguated id too
            citation_id = candidate

        used[citation_id] = body
        definitions.append(
            Definition(term=term, aliases=_acronym_aliases(term), text=body, citation_id=citation_id)
        )
        if scopes is not None and scope:
            scopes[citation_id] = scope

    for element in root.iter():
        if element.tag == f"{NS}Text":
            _add_unmarked(element, parents, commentaries, resolver, add)
            continue
        if element.tag != f"{NS}Term":
            continue
        term_element = element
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
            if unextracted is not None:
                unextracted.append({"term": term, "id": term_element.get("id") or ""})
            else:
                warnings.warn(
                    f"No enclosing ListItem, provision or heading group found for "
                    f"<Term id={term_element.get('id')!r}>; not emitted as a definition.",
                    stacklevel=2,
                )
            continue
        if not is_real_definition(body, term):
            continue  # a mention (a name in an amending list, a repealed section), not a definition
        body = _trailing_text_body(term_element, parents, commentaries) or body
        add(term, body, term_element.get("id") or _slug(term), term_element, resolver.resolve(term_element))

    return definitions


def _add_unmarked(text_element, parents, commentaries, resolver, add):
    """Definitions in a <Text> whose quoted term carries no <Term> markup."""
    if not _is_own_definition_site(text_element, parents):
        return
    marked = {" ".join("".join(t.itertext()).split()) for t in text_element.iter(f"{NS}Term")}
    text, _ = text_of(text_element, commentaries)
    text = strip_pending_marks(text)  # a quote inside a pending pair must not hide the term
    for match in _UNMARKED_RE.finditer(text):
        term = " ".join(match.group(1).split())
        if term in marked or _LABEL_SINGLE_RE.fullmatch(term) or _LABEL_CAPS_RE.fullmatch(term):
            continue
        body = definition_body(text_element, parents, commentaries)
        if body is None or not is_real_definition(body, term):
            continue
        # a sentence that merely quotes a word ("the word “is” means ...") is not a definition site
        if not any(c.isalpha() for c in term):
            continue
        add(term, body, _slug(term), text_element, resolver.resolve(text_element, term=term, label=False))
