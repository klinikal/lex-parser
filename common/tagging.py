"""Tag defined-term usages across parsed provisions.

Jurisdiction-neutral: operates on schema dataclasses, not on source markup,
so both sources.eu and sources.uk use it unchanged. Only the *extraction* of
definitions differs by jurisdiction (EUR-Lex mines a Definitions article by
regex; CLML marks definition sites with <Term> elements) — once you have a
list[Definition], tagging where those terms are used is the same problem.

Note that CLML marks definition *sites* but not *usages* (verified: zero
<Term> elements carry a Ref attribute), so the UK path needs this string
matching just as much as the EU path does.
"""

import re
from dataclasses import replace

from common.schema import TermUse

# Digits are part of a token ("1", "A1", "2023", "1990s"): "scope 1 emissions"
# and "scope 2 emissions" must not collapse to the same words, nor "A1" to "a".
# A token starts with a letter or digit and may continue with either or a hyphen.
_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")


def _stem(word):
    """Reduce a word to a comparable root, covering exactly the suffix
    patterns found in the real 144-term vocabulary (checked directly, not
    assumed) — not a general-purpose stemmer. Applied symmetrically to both
    glossary terms and body-text words, so a plural-form definition (e.g.
    "funds") still matches a singular occurrence ("fund") and vice versa.

    Only plural handling differs from the original stemmer; a word not
    ending in "s" stems exactly as before (no trailing-"e" removal, which
    would conflate note/not, rate/rat, here/her). Sibilant plurals
    (addresses, boxes, branches, dishes, buzzes) drop "-es"; every other
    plural drops just the "s" (services, licences, notices, fees), so it
    agrees with its singular without touching the singular's final "e".
    """
    w = word.lower()
    if any(c.isdigit() for c in w):
        # digit-bearing tokens ("A1", "1990s", "2nd") are identifiers, not
        # inflected words: compared as written (lower-cased), never suffix-stripped.
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("ing") and len(w) > 5:
        return w[:-3]
    if w.endswith("ed") and len(w) > 4:
        return w[:-2]
    if w.endswith(("sses", "xes", "ches", "shes", "zzes")):
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        return w[:-1]
    return w


def _tokenize(text):
    return _TOKEN_RE.findall(text)


def _build_stem_index(definitions, scopes=None):
    """(stemmed word tuple) -> [(canonical_term, citation_id, word_count, scope), ...]

    `scopes` maps a citation_id to the tuple of provision ids its definition is
    restricted to (see `_pick`); a definition not in it applies instrument-wide.

    Several entries can share a stem tuple, and `_pick` chooses between them for
    the unit being tagged: a definition whose scope contains the unit beats an
    instrument-wide one, and among equals the LAST in iteration order wins (as on
    origin/main, where one entry per stem tuple was kept by plain overwrite).
    That is deliberate. Tokens keep their digits, so "scope 1 X" and "scope 2 X"
    are different stem tuples and never collide. What still shares a stem tuple
    is the same expression written as a case or plural variant
    (company/Company/companies, defined at several sites or Parts), and one
    tag per usage is the correct answer for those: tagging every variant only
    multiplies tags without adding meaning. The glossary (define) still keeps
    every definition site; only usage tagging picks one.
    """
    scopes = scopes or {}
    index = {}
    for d in definitions:
        scope = tuple(scopes.get(d.citation_id, ()))
        for term in [d.term, *d.aliases]:
            words = _tokenize(term)
            if not words:
                continue
            stemmed = tuple(_stem(w) for w in words)
            index.setdefault(stemmed, []).append((d.term, d.citation_id, len(words), scope))
    return index


def _in_scope(node_id, scope):
    """True if the unit `node_id` is one of the provisions `scope` names, or
    nested under one (ids nest: regulation-10-3 contains regulation-10-3-c)."""
    return bool(node_id) and any(node_id == s or node_id.startswith(s + "-") for s in scope)


def _pick(entries, node_id):
    """The definition that applies to unit `node_id`, or None.

    An entry with a scope applies only inside it; an unscoped one applies
    everywhere. Where both apply the scoped one wins (a term redefined for one
    regulation means that there), then the last defined."""
    applicable = [e for e in entries if not e[3] or _in_scope(node_id, e[3])]
    if not applicable:
        return None
    return ([e for e in applicable if e[3]] or applicable)[-1]


# Fixed phrases in which a defined word is just part of the idiom, listed as
# stemmed token runs. Deliberately tiny: each entry must be a phrase in which the
# word is NEVER the defined term. "take into account" is the one found in real
# use (the MLRs define "account" for one paragraph and use the idiom throughout).
_IDIOMS = (("into", "account"),)

# A capitalised run joined only by these lower-case words is one proper name
# ("Persons with Significant Control", "Companies House of ...").
_NAME_CONNECTORS = {"of", "with", "and", "for", "the", "in", "on"}


def _idiom_positions(stems):
    blocked = set()
    for idiom in _IDIOMS:
        for i in range(len(stems) - len(idiom) + 1):
            if tuple(stems[i : i + len(idiom)]) == idiom:
                blocked.update(range(i, i + len(idiom)))
    return blocked


def _inside_proper_name(tokens, start, length, term):
    """True if the match is part of a capitalised proper name rather than a use
    of the (lower-case) defined term: "Upper Tribunal" is not a use of
    "tribunal", nor "Persons with Significant Control" of "control".

    Decided mechanically: the glossary term itself is written in lower case, the
    matched words in the text are capitalised, and they sit in a run of at least
    two capitalised words (lower-case connectors such as "with"/"of" allowed
    between). A lone capitalised word is left alone: it is a sentence start.
    Terms that are themselves capitalised ("the FCA", "Annex 1 financial
    institution") never take this path.
    """
    words = _tokenize(term)
    if any(w[:1].isupper() for w in words):
        return False
    matched = tokens[start : start + length]
    if not all(t[:1].isupper() for t in matched):
        return False
    capitalised = len(matched)
    j = start - 1
    while j >= 0 and (tokens[j][:1].isupper() or tokens[j].lower() in _NAME_CONNECTORS):
        if tokens[j][:1].isupper():
            capitalised += 1
        elif not (j - 1 >= 0 and tokens[j - 1][:1].isupper()):
            break
        j -= 1
    j = start + length
    while j < len(tokens) and (tokens[j][:1].isupper() or tokens[j].lower() in _NAME_CONNECTORS):
        if tokens[j][:1].isupper():
            capitalised += 1
        elif not (j + 1 < len(tokens) and tokens[j + 1][:1].isupper()):
            break
        j += 1
    return capitalised >= 2


_MAX_LEN = {}  # id(stem_index) -> (stem_index, longest term in words); holding the index keeps the id stable


def _max_len(stem_index):
    hit = _MAX_LEN.get(id(stem_index))
    if hit is None or hit[0] is not stem_index:
        if len(_MAX_LEN) > 8:
            _MAX_LEN.clear()
        hit = _MAX_LEN[id(stem_index)] = (stem_index, max(e[2] for entries in stem_index.values() for e in entries))
    return hit[1]


def _find_usages(text, stem_index, exclude_citation, node_id=None):
    """Deduplicated list of TermUse for every defined term found in `text`,
    excluding a term's own defining point (no self-reference). Longest match
    wins at each token position, so a longer term isn't also reported via one
    of its own sub-phrases matching a shorter term.

    `node_id` is the unit being tagged; a definition restricted to some
    provisions (see `_pick`) is only used inside them. Words inside a fixed
    idiom or a capitalised proper name are not uses (see `_IDIOMS`,
    `_inside_proper_name`); the match is consumed so no sub-term is tagged
    from inside it either.
    """
    if not stem_index:
        return []
    tokens = _tokenize(text)
    stems = [_stem(t) for t in tokens]
    max_len = _max_len(stem_index)
    idiom = _idiom_positions(stems)
    seen = {}
    i = 0
    while i < len(stems):
        matched_len = 0
        for length in range(min(max_len, len(stems) - i), 0, -1):
            entries = stem_index.get(tuple(stems[i : i + length]))
            if not entries:
                continue
            chosen = _pick(entries, node_id)
            if chosen is None:
                continue  # defined, but not for this unit: try a shorter match
            term, citation_id, _, _ = chosen
            matched_len = length
            if idiom.intersection(range(i, i + length)) or _inside_proper_name(tokens, i, length, term):
                break
            if citation_id != exclude_citation:
                seen[(term, citation_id)] = True
            break
        i += matched_len if matched_len else 1
    return [TermUse(term=term, citation_id=citation_id) for term, citation_id in seen]


def _own_usages(node, stem_index, untagged):
    """terms_used for a node's own text, trailing_text and any text printed
    between its sub-points (Canada's `interstitial`), not its children."""
    if node.id in untagged:
        return []
    terms_used = _find_usages(node.text, stem_index, node.id, node.id)
    extra = [node.trailing_text] if node.trailing_text else []
    extra += [between["text"] for between in getattr(node, "interstitial", None) or []]
    for text in extra:
        for tu in _find_usages(text, stem_index, node.id, node.id):
            if tu not in terms_used:
                terms_used.append(tu)
    return terms_used


def _tag_point(point, stem_index, untagged=frozenset()):
    if getattr(point, "quoted", False):
        return point  # quoted amending text is another instrument's words, not this one's use of its terms
    sub_points = [_tag_point(sp, stem_index, untagged) for sp in point.sub_points]
    return replace(point, terms_used=_own_usages(point, stem_index, untagged), sub_points=sub_points)


def _tag_paragraph(paragraph, stem_index, untagged=frozenset()):
    points = [_tag_point(pt, stem_index, untagged) for pt in paragraph.points]
    return replace(paragraph, terms_used=_own_usages(paragraph, stem_index, untagged), points=points)


def tag_usages(recitals, articles, annexes, definitions, scopes=None, untagged=frozenset()):
    """Return (recitals, articles, annexes) with terms_used populated on
    every text-bearing node: recitals, paragraph/point text + trailing_text
    (recursing through sub_points), and annex items (which reuse Point).

    `scopes` (citation_id -> provision ids) restricts a definition to the
    provisions its own wording names; `untagged` is a set of unit ids whose own
    text is quoted text of another instrument (an amending instruction) and so
    is not this instrument's use of its terms. Both default to "no restriction",
    which is how EU documents are tagged.
    """
    stem_index = _build_stem_index(definitions, scopes)

    tagged_recitals = [
        replace(r, terms_used=_find_usages(r.text, stem_index, r.id)) for r in recitals
    ]

    tagged_articles = []
    for art in articles:
        paragraphs = [_tag_paragraph(p, stem_index, untagged) for p in art.paragraphs]
        tagged_articles.append(replace(art, paragraphs=paragraphs))

    tagged_annexes = []
    for anx in annexes:
        parts = [
            replace(part, items=[_tag_point(item, stem_index, untagged) for item in part.items])
            for part in anx.parts
        ]
        tagged_annexes.append(replace(anx, parts=parts))

    return tagged_recitals, tagged_articles, tagged_annexes
