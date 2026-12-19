"""Glossary for `define`: every Definition-style entry, one per definition SITE.

OPC drafting puts definitions in `Definition` paragraphs inside an
interpretation section ("account includes: ..."). The walker keeps each as a
point carrying its `term`; this reads them back out in the Australian
Definition shape (`AuDefinition`, the shared Definition plus four fields).
Like sources/uk, a term defined at two sites (a Part-specific meaning,
or a definition and its later redefinition) yields both entries; nothing is
deduplicated by term text.

What the extra fields say, so a caller can tell which entry is THE definition:

  scope      where the definition applies: "this Act" (the "In this Act:" lead-in, s 9), a section
             ("section 556"), or the Part/Division/Chapter the "In this Part:" lead-in is printed in ("Part 5C.1").
  scope_id   the id of the lead-in unit it sits under.
  kind       "definition", or "signpost": the entry only says where the real definition is ("X has the meaning
             given by section 766C", "X: see subsection 767A(3)") and has no list of its own.
  points_to  for a signpost: the section(s) it names that exist in this document, as ids, then
             `defined_at`: the citation_ids of definitions of the same term printed in those sections.
"""

import re

from sources.au.model import AuDefinition

_SHORT_FOR = re.compile(r"\(short for ([^)]+)\)", re.I)
_IS_SHORT_FOR = re.compile(r"\bis short for ([^.;:]+)", re.I)
_QUOTES = "\u201c\u201d\u2018\u2019\"' "
_SIGNPOST = re.compile(
    r"^(?:,[^,:]*,)?\s*(?:(?:has|have)\s+(?:the|a)\s+(?:same\s+)?meaning\s+(?:given\s+by|affected\s+by|as\s+in|in)\b|:\s*see\b)",
    re.I,
)
_LEAD_IN = re.compile(r"^\s*In\s+(?:this|these)\s+([A-Za-z]+)", re.I)
_REF = re.compile(r"\b(?:sections?|subsections?|regulations?|rules?|clauses?)\s+((?:\d+[A-Z]{0,6}(?:-\d+)?(?:\([0-9A-Za-z]+\))*(?:\s*(?:,|and|or|to)\s*)?)+)", re.I)
_NUMBER = re.compile(r"\d+[A-Z]{0,6}(?:-\d+)?")
_STRUCTURE = ("Chapter", "Part", "Division", "Subdivision", "Schedule")


def _full_text(point) -> str:
    """Every word of the definition site, in the order printed.

    Unnumbered words printed BETWEEN two sub-points ("but does not include the following:", "It does not
    cover:") are the point's `interstitial`; leaving them out would turn an exclusion list into an inclusion list.
    """
    parts = [point.text]
    between = {}
    for item in point.interstitial:
        between.setdefault(item["after"], []).append(item["text"])
    for sub in point.sub_points:
        parts.append(f"({sub.key}) {_full_text(sub)}" if sub.key else _full_text(sub))
        parts.extend(between.pop(sub.id, []))
    if between:  # an interstitial anchored on an id that is not a sub-point: never drop it silently
        raise ValueError(f"interstitial after {sorted(between)} names no sub-point of {point.id}")
    if point.trailing_text:
        parts.append(point.trailing_text)
    return " ".join(p for p in parts if p)


def _aliases(term: str, text: str) -> list[str]:
    found = _SHORT_FOR.findall(text)
    m = _IS_SHORT_FOR.match(text[len(term):]) if text.startswith(term) else None
    if m:
        found.append(m.group(1))
    out = []
    for alias in found:
        alias = alias.strip(_QUOTES)
        alias = re.sub(r"^the\s+", "", alias, flags=re.I)
        if alias and alias not in out:
            out.append(alias)
    return out


def _scope(lead: str, article_label: str, ancestry: list[str]) -> str:
    m = _LEAD_IN.match(lead or "")
    word = m.group(1) if m else ""
    for kind in _STRUCTURE:
        if word.lower() == kind.lower():
            idx = [i for i, a in enumerate(ancestry) if a.startswith(kind + " ")]
            if not idx:
                return article_label
            # a Division or Subdivision number repeats from Part to Part: name it from its Part down
            start = next((i for i in range(idx[-1], -1, -1) if ancestry[i].startswith(("Part ", "Chapter "))), idx[-1])
            return ", ".join(ancestry[start:idx[-1] + 1])
    if word.lower() in ("act", "regulations", "rules", "instrument", "standard", "determination", "code"):
        return f"this {word}" if word.lower() in ("act", "instrument", "standard", "determination", "code") else f"these {word}"
    return article_label  # "In this section:", or a lead-in this reader does not know: the provision it is printed in


def _walk(points, lead_node):
    """(definition point, the node whose text is the lead-in it sits under)."""
    for point in points:
        if point.term:
            yield point, lead_node
        yield from _walk(point.sub_points, point if not point.term else lead_node)


def extract_definitions(articles, annexes) -> list[AuDefinition]:
    found = []  # (point, lead node, owning label, ancestry, article)
    for article in articles:
        for paragraph in article.paragraphs:
            for point, lead in _walk(paragraph.points, paragraph):
                found.append((point, lead, article.label, list(getattr(article, "ancestry", []) or []), article))
    for annex in annexes:
        for part in annex.parts:
            for point, lead in _walk(part.items, None):
                found.append((point, lead, part.label or annex.label, list(getattr(annex, "ancestry", []) or []) + [annex.label], None))
    by_number = {a.number: a for a in articles if getattr(a, "kind", "operative") != "guide"}
    out = []
    for point, lead, label, ancestry, _article in found:
        text = _full_text(point)
        lead_text = getattr(lead, "text", "") if lead is not None else ""
        rest = text[len(point.term):] if text.startswith(point.term) else text
        signpost = not point.sub_points and bool(_SIGNPOST.match(rest))
        out.append(AuDefinition(
            term=point.term, aliases=_aliases(point.term, text), text=text, citation_id=point.id,
            scope=_scope(lead_text, label, ancestry), scope_id=getattr(lead, "id", "") or "",
            kind="signpost" if signpost else "definition",
        ))
    # a signpost names where the real definition is: resolve the sections to ids, then to definitions of the term there
    defined_in: dict = {}
    for d, (point, _lead, _label, _anc, article) in zip(out, found):
        if d.kind == "definition" and article is not None:
            defined_in.setdefault((d.term.lower(), article.id), []).append(d.citation_id)
    for d, (point, *_rest) in zip(out, found):
        if d.kind != "signpost":
            continue
        numbers = []
        for ref in _REF.finditer(d.text[len(d.term):]):
            numbers.extend(_NUMBER.findall(re.sub(r"\([0-9A-Za-z]+\)", "", ref.group(1))))
        ids = []
        for n in numbers:
            art = by_number.get(n)
            if art is not None and art.id not in ids:
                ids.append(art.id)
        d.points_to = ids
        d.defined_at = [c for i in ids for c in defined_in.get((d.term.lower(), i), [])]
    return out
