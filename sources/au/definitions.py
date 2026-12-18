"""Glossary for `define`: every Definition-style entry, one per definition SITE.

OPC drafting puts definitions in `Definition` paragraphs inside an
interpretation section ("account includes: ..."). The walker keeps each as a
point carrying its `term`; this reads them back out in the shared Definition
shape. Like sources/uk, a term defined at two sites (a Part-specific meaning,
or a definition and its later redefinition) yields both entries; nothing is
deduplicated by term text.
"""

import re

from common.schema import Definition

_SHORT_FOR = re.compile(r"\(short for ([^)]+)\)", re.I)


def _full_text(point) -> str:
    parts = [point.text]
    for sub in point.sub_points:
        parts.append(f"({sub.key}) {_full_text(sub)}" if sub.key else _full_text(sub))
    if point.trailing_text:
        parts.append(point.trailing_text)
    return " ".join(p for p in parts if p)


def _walk(points):
    for point in points:
        if point.term:
            yield point
        yield from _walk(point.sub_points)


def extract_definitions(articles, annexes) -> list[Definition]:
    found = []
    for article in articles:
        for paragraph in article.paragraphs:
            found.extend(_walk(paragraph.points))
    for annex in annexes:
        for part in annex.parts:
            found.extend(_walk(part.items))
    out = []
    for point in found:
        text = _full_text(point)
        aliases = [a.strip() for a in _SHORT_FOR.findall(text)]
        out.append(Definition(term=point.term, aliases=aliases, text=text, citation_id=point.id))
    return out
