"""Turn one Handbook provision's HTML `Content` into structured units. No I/O.

The API gives each provision as an HTML blob: sub-paragraphs are nested
`<li class="subpara1|2|3|4">` items whose label ("(1)", "(a)", "(i)") is the
first text in the item, Glossary terms are `<a class="autodeftext"
href="/glossary/G430">` links, and cross-references are `<a href="/handbook/
<chapter>/<section>#p<ProvisionId>">COBS 4.10.9AR(3)(a)</a>` links.

`structure(provision)` returns the extra fields the loader stores beside the
API's own record (which is kept unchanged, so every existing reader still
works): see `STRUCTURED_KEYS`.
"""

import hashlib
import html
import json
import re

from bs4 import BeautifulSoup, NavigableString, Tag

TYPE_CODES = {
    "Rules": "R",
    "Guidance": "G",
    "Evidential Provisions": "E",
    "Directions": "D",
    "UK Legislation": "UK",
    "EU Legislation": "EU",
}

STRUCTURED_KEYS = ("type_code", "content_hash", "text", "links", "glossary_term_ids", "units")

_SPACE = re.compile(r"\s+")
_LABEL = re.compile(r"^\s*\(([^)\s]{1,12})\)")
_LEVEL = re.compile(r"^subpara(\d+)$")
_GLOSSARY_HREF = re.compile(r"^/glossary/([A-Za-z0-9]+)$")
_HANDBOOK_HREF = re.compile(r"^(?:https?://[^/]*)?/handbook/([A-Za-z0-9]+)(?:/([A-Za-z0-9]+))?(?:#(.+))?$")


def collapse(text: str) -> str:
    return _SPACE.sub(" ", html.unescape(text or "")).strip()


def content_hash(raw: dict) -> str:
    """Identity of a provision's content for refresh deltas: the API's own record without its row `Id`."""
    body = {key: value for key, value in raw.items() if key != "Id" and key not in STRUCTURED_KEYS}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def link_of(anchor: Tag) -> dict | None:
    """One `<a>` as a citation record, or None for an anchor with no target (`<a name=...>`)."""
    href = (anchor.get("href") or "").strip()
    if not href:
        return None
    text = collapse(anchor.get_text(" "))
    found = _GLOSSARY_HREF.match(href)
    if found:
        return {"kind": "glossary", "text": text, "term_id": found.group(1)}
    found = _HANDBOOK_HREF.match(href)
    if found:
        link = {"kind": "handbook", "text": text, "chapter_id": found.group(1), "href": href}
        if found.group(3) and re.fullmatch(r"p\d+", found.group(3)):
            link["provision_id"] = found.group(3)
        return link
    kind = "external" if re.match(r"^(?:https?://|www\.)", href, re.I) else "other"
    return {"kind": kind, "text": text, "href": href}


def _links(tag: Tag) -> list[dict]:
    seen, out = set(), []
    for anchor in tag.find_all("a"):
        link = link_of(anchor)
        if link is None:
            continue
        key = json.dumps(link, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(link)
    return out


def _is_sub(tag) -> bool:
    return isinstance(tag, Tag) and tag.name == "li" and any(_LEVEL.match(c) for c in tag.get("class", []))


def _own_text(item: Tag) -> str:
    """The item's text without its nested sub-paragraphs (they are units of their own)."""
    parts = []

    def walk(node):
        for child in node.children:
            if isinstance(child, NavigableString):
                parts.append(str(child))
            elif _is_sub(child):
                continue
            else:
                walk(child)

    walk(item)
    return collapse(" ".join(parts))


def _own_links(item: Tag) -> list[dict]:
    links = []
    for anchor in item.find_all("a"):
        parent = anchor.find_parent(_is_sub)
        if parent is item:
            link = link_of(anchor)
            if link is not None and link not in links:
                links.append(link)
    return links


def _level(item: Tag) -> int:
    for name in item.get("class", []):
        found = _LEVEL.match(name)
        if found:
            return int(found.group(1))
    raise ValueError("not a sub-paragraph")


def sub_paragraphs(soup: BeautifulSoup, provision_name: str) -> list[dict]:
    """Every `subpara` item in document order, each with a stable id such as `COBS 4.5.2(1A)` or `COBS 4.5.2(2)(a)`.

    The id is the provision name plus the labels of the item and its parents. An item with no printed label
    takes its position in the provision (`[3]`); an id that would repeat gets `~2`, `~3` so every unit keeps one.
    """
    units, stack, taken = [], [], {}
    for item in soup.find_all(_is_sub):
        level = _level(item)
        text = _own_text(item)
        found = _LABEL.match(text)
        label = found.group(1) if found else None
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, f"({label})" if label else f"[{len(units) + 1}]"))
        path = "".join(part for _level_, part in stack)
        unit_id = f"{provision_name}{path}"
        taken[unit_id] = taken.get(unit_id, 0) + 1
        if taken[unit_id] > 1:
            unit_id = f"{unit_id}~{taken[unit_id]}"
        body = text[found.end():].strip() if found else text
        classes = item.get("class", [])
        unit = {
            "id": unit_id,
            "label": f"({label})" if label else None,
            "level": level,
            "text": body,
            "links": _own_links(item),
        }
        if item.get("id"):
            unit["anchor"] = item["id"]
        if "deleted" in classes:
            unit["deleted"] = True
        units.append(unit)
    return units


def structure(provision: dict) -> dict:
    """The structured fields for one API provision record (see STRUCTURED_KEYS)."""
    soup = BeautifulSoup(provision.get("Content") or "", "html.parser")
    links = _links(soup)
    return {
        "type_code": TYPE_CODES.get(provision.get("ProvisionType") or ""),
        "content_hash": content_hash(provision),
        "text": collapse(soup.get_text(" ")),
        "links": links,
        "glossary_term_ids": sorted({link["term_id"] for link in links if link["kind"] == "glossary"}),
        "units": sub_paragraphs(soup, provision.get("ProvisionName") or ""),
    }
