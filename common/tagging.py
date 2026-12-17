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

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z\-]*")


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


def _build_stem_index(definitions):
    """(stemmed word tuple) -> list of (canonical_term, citation_id, word_count)

    Several definitions can share a stem tuple. Two cases, treated differently:

    * Different terms (a term and its plural defined separately, e.g.
      "service" and "services"): all are kept, in definition order, and a
      usage is tagged with each.
    * The same term text defined at several sites (UK Acts redefine a term
      per Part): ONE entry per distinct term text, citing the LAST definition
      in iteration order (what a plain overwrite gives, and what origin/main
      did). Tagging every site would multiply tags without adding meaning;
      glossary/define still preserve every site.

    An alias repeating its own term is not a collision.
    """
    index = {}
    for d in definitions:
        for term in [d.term, *d.aliases]:
            words = _tokenize(term)
            if not words:
                continue
            stemmed = tuple(_stem(w) for w in words)
            # keyed by canonical term text (case as stored); re-assignment
            # keeps the first insertion position but takes the last citation.
            index.setdefault(stemmed, {})[d.term] = (d.term, d.citation_id, len(words))
    return {k: list(v.values()) for k, v in index.items()}


def _find_usages(text, stem_index, exclude_citation):
    """Deduplicated list of TermUse for every defined term found in `text`,
    excluding a term's own defining point (no self-reference: an index entry
    whose chosen citation is `exclude_citation` is skipped, others at the same
    stem still tag). Longest match
    wins at each token position, so a longer term isn't also reported via one
    of its own sub-phrases matching a shorter term.
    """
    if not stem_index:
        return []
    tokens = _tokenize(text)
    stems = [_stem(t) for t in tokens]
    max_len = max(e[2] for v in stem_index.values() for e in v)
    seen = {}
    i = 0
    while i < len(stems):
        matched_len = 0
        for length in range(min(max_len, len(stems) - i), 0, -1):
            window = tuple(stems[i : i + length])
            if window in stem_index:
                for term, citation_id, _ in stem_index[window]:
                    if citation_id != exclude_citation:
                        seen[(term, citation_id)] = True
                matched_len = length
                break
        i += matched_len if matched_len else 1
    return [TermUse(term=term, citation_id=citation_id) for term, citation_id in seen]


def _tag_point(point, stem_index):
    terms_used = _find_usages(point.text, stem_index, point.id)
    if point.trailing_text:
        for tu in _find_usages(point.trailing_text, stem_index, point.id):
            if tu not in terms_used:
                terms_used.append(tu)
    sub_points = [_tag_point(sp, stem_index) for sp in point.sub_points]
    return replace(point, terms_used=terms_used, sub_points=sub_points)


def _tag_paragraph(paragraph, stem_index):
    terms_used = _find_usages(paragraph.text, stem_index, paragraph.id)
    if paragraph.trailing_text:
        for tu in _find_usages(paragraph.trailing_text, stem_index, paragraph.id):
            if tu not in terms_used:
                terms_used.append(tu)
    points = [_tag_point(pt, stem_index) for pt in paragraph.points]
    return replace(paragraph, terms_used=terms_used, points=points)


def tag_usages(recitals, articles, annexes, definitions):
    """Return (recitals, articles, annexes) with terms_used populated on
    every text-bearing node: recitals, paragraph/point text + trailing_text
    (recursing through sub_points), and annex items (which reuse Point).
    """
    stem_index = _build_stem_index(definitions)

    tagged_recitals = [
        replace(r, terms_used=_find_usages(r.text, stem_index, r.id)) for r in recitals
    ]

    tagged_articles = []
    for art in articles:
        paragraphs = [_tag_paragraph(p, stem_index) for p in art.paragraphs]
        tagged_articles.append(replace(art, paragraphs=paragraphs))

    tagged_annexes = []
    for anx in annexes:
        parts = [
            replace(part, items=[_tag_point(item, stem_index) for item in part.items])
            for part in anx.parts
        ]
        tagged_annexes.append(replace(anx, parts=parts))

    return tagged_recitals, tagged_articles, tagged_annexes
