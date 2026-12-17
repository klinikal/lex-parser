"""Glossary extraction for Irish instruments.

Irish interpretation provisions list definitions as paragraphs that open with the
defined term in quotes: `"Minister" means the Minister for Justice;`. Acts print the
quotes as <odq/>...<cdq/>, S.I.s as curly quotes, and the LRC's additions use straight
quotes. A paragraph is a definition when it opens with one or more quoted terms and then
says what they mean ("means", "includes", "has the meaning ...", "shall be construed ...").

Text quoted from another instrument inside an amending provision (a "-q<n>" point) defines
a term of THAT instrument and is never read. A definition's text is its paragraph plus its
sub-paragraphs, so a list definition ("... any of the following: (a) ... (b) ...") is whole.
"""

import re

from common.schema import Definition

_QUOTES = "\u201c\"\u2018"
_TERM_RE = re.compile(r"[\u201c\"]([^\u201d\"]{1,120})[\u201d\"]")
_LEAD_RE = re.compile(
    r"^(?:[\u201c\"][^\u201d\"]{1,120}[\u201d\"](?:\s*(?:,|and|or)\s*)?)+"
)
_MEANS_RE = re.compile(
    r"^\s*(?:,?\s*[^\u201c\"]{0,60}?)?\b(means|includes?|has|have|shall|is|are|does|in relation|"
    r"construed|where|refers?)\b",
    re.IGNORECASE,
)


def _full_text(node) -> str:
    parts = [node.text]
    children = getattr(node, "sub_points", None)
    if children is None:
        children = node.points
    for child in children:
        key = f"({child.key}) " if child.key else ""
        parts.append(key + _full_text(child))
    trailing = getattr(node, "trailing_text", "")
    if trailing:
        parts.append(trailing)
    return " ".join(p for p in parts if p)


def _walk(node):
    yield node
    for child in getattr(node, "points", []) + getattr(node, "sub_points", []):
        if "-q" in child.id.rsplit("-", 1)[-1][:2] and child.key == "":
            continue  # quoted amending text
        yield from _walk(child)


def _is_quote_point(node) -> bool:
    return node.key == "" and re.search(r"-q\d+$", node.id) is not None


def extract_definitions(articles, annexes) -> list[Definition]:
    found = []
    for article in articles:
        for paragraph in article.paragraphs:
            stack = [paragraph]
            while stack:
                node = stack.pop(0)
                children = list(getattr(node, "points", None) or []) + list(getattr(node, "sub_points", None) or [])
                stack = [c for c in children if not _is_quote_point(c)] + stack
                text = node.text
                lead = _LEAD_RE.match(text)
                if not lead:
                    continue
                if not _MEANS_RE.match(text[lead.end():]):
                    continue
                terms = _TERM_RE.findall(lead.group(0))
                if not terms:
                    continue
                found.append(Definition(
                    term=terms[0].strip(), aliases=[t.strip() for t in terms[1:]],
                    text=_full_text(node), citation_id=node.id,
                ))
    return found
