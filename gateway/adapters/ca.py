"""Canada adapter: cached Justice Canada output -> flat provisions.

Reads only. document_id is the citation a caller holds: "B-1.01" for an Act,
"SOR/2002-184", "SI/2000-100" or "C.R.C., c. 870" for a regulation (the file
stem replaces "/" with "-" and spaces with "_"). English text only; French is
equally authoritative and is not served (document.language is "en").

Units carry extra keys beyond the shared shape: `title` (the marginal note),
`status` ("" in force, "repealed", "not_in_force"), for a provision not
yet in force with a known date, `in_force_from`, and, on a schedule table row,
`table_row` (`table_id`, `section` header|body, `row`, `cells` in column order,
`spans` of the spanning cells in the row, and the table's `header_rows`,
`caption` and `title`); `text` stays the cells joined with " | ". Text printed between two items of a list
("together with") is its own unit `<owner id>-cont-<n>` with `kind` "continuation", labelled through its owner
and placed after the item it follows. A caller MUST look at `status` before quoting a unit as current law.
"""

import json
import re

from common.paths import OUTPUT_DIR
from gateway.schema import mark_descendants, place, provision
from sources.ca.resolve import UnresolvableReference, document_id_for_stem, pinpoint_label, stem
from sources.ca.resolve import parse_reference

NAME = "ca"
LAYERS = ("legislation",)  # what every document of this source is (gateway/README.md, "Layers")
CAPABILITIES = frozenset({"get", "search", "define", "validate", "ingest"})

CA_OUTPUT_DIR = OUTPUT_DIR / "ca"


def _path_for(document_id):
    return CA_OUTPUT_DIR / f"{stem(document_id)}.json"


def uncached_hint(document_id):
    from common.atomic import failed_parse_note

    return failed_parse_note(_path_for(document_id))


def cache_files():
    """Every file documents() and provisions() read, for the search index's staleness check."""
    return sorted(CA_OUTPUT_DIR.glob("*.json")) if CA_OUTPUT_DIR.exists() else []


def cache_paths():
    """{document_id: the file documents() lists it from}: the index re-reads a document when its file changes."""
    return {document_id: _path_for(document_id) for document_id in documents()}


def documents():
    if not CA_OUTPUT_DIR.exists():
        return []
    return sorted(document_id_for_stem(path.stem) for path in CA_OUTPUT_DIR.glob("*.json"))


def resolve(ref):
    try:
        _kind, document_id, pin = parse_reference(ref)
    except UnresolvableReference:
        return None
    return document_id, pinpoint_label(pin)


def document(document_id):
    path = _path_for(document_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def definitions(document_id=None):
    data = document(document_id) if document_id else None
    return list(data.get("definitions", [])) if data else []


def _full_text(node):
    return " ".join(t for t in (node.get("text", ""), node.get("trailing_text", "")) if t)


def _all_ids(tree):
    if isinstance(tree, dict):
        found = {tree["id"]} if isinstance(tree.get("id"), str) else set()
        for value in tree.values():
            found |= _all_ids(value)
        return found
    if isinstance(tree, list):
        return set().union(set(), *(_all_ids(v) for v in tree))
    return set()


def _fresh(base, taken):
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f"{base}-{n}"
    taken.add(candidate)
    return candidate


def _is_text(value):
    return bool(value) and not re.fullmatch(r"[\s.\u2026]*", value)


def _extra(node, article=None):
    out = {"title": node.get("title", ""), "status": node.get("status", "")}
    since = node.get("in_force_from") or (article or {}).get("in_force_from") or ""
    if since:
        out["in_force_from"] = since
    if not out["status"] and article is not None and article.get("status"):
        out["status"] = article["status"]  # a node inherits its section's status
    return out


def _own(owners, where, unit_id):
    owners.setdefault(where, []).append(unit_id)


def _row_tables(part):
    """item id -> the structure of the table row it flattens: its cells, spans and the table's header and caption."""
    found = {}
    for table in part.get("tables", []):
        for kind, ids, rows in (("header", table.get("header_row_ids", []), table.get("header_rows", [])),
                                ("body", table.get("row_ids", []), table.get("rows", []))):
            for n, (item_id, cells) in enumerate(zip(ids, rows)):
                found[item_id] = {
                    "table_id": table["id"], "section": kind, "row": n, "cells": cells,
                    "spans": [s for s in table.get("spans", []) if s["section"] == kind and s["row"] == n],
                    "header_rows": table.get("header_rows", []), "caption": table.get("caption", ""),
                    "title": table.get("title", ""), "footnotes": table.get("footnotes", []),
                }
    return found


def _table_edges(part):
    """(first, last): item id -> the tables whose first / last row it is. A table's caption and title are
    served as one unit just before its first row, its footnotes after its last; rowless tables under ""."""
    first, last = {}, {}
    for table in part.get("tables", []):
        ids = table.get("header_row_ids", []) + table.get("row_ids", [])
        if ids:
            first.setdefault(ids[0], []).append(table)
            last.setdefault(ids[-1], []).append(table)
        else:
            first.setdefault("", []).append(table)
    return first, last


def _table_notes(table, part, annex, kind, document_id, url, out, taken, owners):
    label = f"{part.get('label') or annex['label']}, table {table['id'].rsplit('-', 1)[-1]}"
    if kind == "caption":
        text = " ".join(t for t in (table.get("caption", ""), table.get("title", "")) if t)
        if _is_text(text):
            unit_id = _fresh(table["id"] + "-caption", taken)
            for key in ("caption", "title"):
                _own(owners, f"{table['id']}.{key}", unit_id)
            out.append(provision(NAME, document_id, unit_id, label + " caption", text, url,
                                 title=part.get("title") or "", status=""))
        return
    for n, note in enumerate(table.get("footnotes", []), 1):
        if _is_text(note):
            unit_id = _fresh(f"{table['id']}-footnote-{n}", taken)
            _own(owners, f"{table['id']}.footnote{n}", unit_id)
            out.append(provision(NAME, document_id, unit_id, f"{label} footnote {n}", note, url,
                                 title=part.get("title") or "", status=""))


def _add_node(node, children, document_id, url, out, taken, owners, article, rows=None):
    label = node.get("label") or node["id"]
    extra = _extra(node, article)
    if rows and node["id"] in rows:
        extra["table_row"] = rows[node["id"]]
    _own(owners, node["id"] + ".text", node["id"])
    if not children:
        _own(owners, node["id"] + ".trailing_text", node["id"])
        out.append(provision(NAME, document_id, node["id"], label, _full_text(node), url, **extra))
        return
    out.append(provision(NAME, document_id, node["id"], label, node.get("text", ""), url, **extra))
    start = len(out)
    between = {}
    for k, item in enumerate(node.get("interstitial") or [], 1):
        between.setdefault(item["after"], []).append((k, item["text"]))
    for child in children:
        _add_node(child, child.get("sub_points", []), document_id, url, out, taken, owners, article)
        # words of this node printed between two of its items ("together with"), served where they were printed
        for k, text_between in between.pop(child["id"], []):
            cont = _fresh(f"{node['id']}-cont-{k}", taken)
            _own(owners, f"{node['id']}.interstitial{k}", cont)
            out.append(provision(NAME, document_id, cont, label, text_between, url, kind="continuation", **extra))
    if node.get("trailing_text"):
        closing = _fresh(node["id"] + "-closing", taken)
        _own(owners, node["id"] + ".trailing_text", closing)
        out.append(provision(NAME, document_id, closing, label, node["trailing_text"], url, **extra))
    mark_descendants(out, start, node)


def provisions(document_id):
    data = document(document_id)
    if data is None:
        return None
    return _build(data, document_id)[0]


def _divisions(data):
    """{article id: the headings it stands under, outermost first} from the document's `headings` (each says the
    article it comes before and its level). A heading is named by its printed label ("PART I"), else its title."""
    before = {}
    for heading in data.get("headings", ()):
        before.setdefault(heading.get("before"), []).append(heading)
    stack, out = [], {}
    for article in data.get("articles", []):
        for heading in before.get(article["id"], ()):
            stack = [entry for entry in stack if entry[0] < heading["level"]]
            stack.append((heading["level"], heading.get("label") or heading.get("title") or ""))
        out[article["id"]] = [name for _level, name in stack if name]
    return out


def _build(data, document_id):
    """(units, owners): flat units and, per parser field, the unit id(s) serving it."""
    owners = {}
    url = (data.get("document") or {}).get("source_url")
    out = []
    taken = _all_ids(data)
    divisions = _divisions(data)
    for article in data.get("articles", []):
        start = len(out)
        for paragraph in article.get("paragraphs", []):
            _add_node(paragraph, paragraph.get("points", []), document_id, url, out, taken, owners, article)
        if _is_text(article.get("trailing_text")):
            closing = _fresh(article["id"] + "-closing", taken)
            _own(owners, article["id"] + ".trailing_text", closing)
            out.append(provision(NAME, document_id, closing, article["label"], article["trailing_text"], url,
                                 **_extra(article)))
        mark_descendants(out, start, article)
        place(out[start:], article.get("title"), divisions.get(article["id"], ()))
    for annex in data.get("annexes", []):
        start = len(out)
        for n, part in enumerate(annex.get("parts", []), 1):
            rows = _row_tables(part)
            opening, closing = _table_edges(part)
            for item in part.get("items", []):
                for table in opening.get(item["id"], []):
                    _table_notes(table, part, annex, "caption", document_id, url, out, taken, owners)
                _add_node(item, item.get("sub_points", []), document_id, url, out, taken, owners, None, rows)
                for table in closing.get(item["id"], []):
                    _table_notes(table, part, annex, "footnotes", document_id, url, out, taken, owners)
            for table in opening.get("", []):  # a table with no rows: its notes still need a place
                _table_notes(table, part, annex, "caption", document_id, url, out, taken, owners)
                _table_notes(table, part, annex, "footnotes", document_id, url, out, taken, owners)
            if _is_text(part.get("trailing_text")):
                unit_id = _fresh(f"{annex['id']}-text-{n}", taken)
                _own(owners, f"{annex['id']}.part{n}.trailing_text", unit_id)
                out.append(provision(NAME, document_id, unit_id, part.get("label") or annex["label"],
                                     part["trailing_text"], url, title=part.get("title") or "", status=""))
        mark_descendants(out, start, annex)
        place(out[start:], annex.get("title"), [annex.get("label") or annex["id"]])
    # `preliminary` (preamble, enacting words), `headings` and `recent_amendments` are not
    # flattened: they are context, not citable provisions.
    return out, owners


def _fields(data):
    def node_fields(node):
        for key in ("text", "trailing_text"):
            yield node["id"] + "." + key, node.get(key)
        for k, item in enumerate(node.get("interstitial") or [], 1):
            yield f"{node['id']}.interstitial{k}", item["text"]
        for child in node.get("points", []) + node.get("sub_points", []):
            yield from node_fields(child)

    for article in data.get("articles", []):
        yield article["id"] + ".trailing_text", article.get("trailing_text")
        for paragraph in article.get("paragraphs", []):
            yield from node_fields(paragraph)
    for annex in data.get("annexes", []):
        for n, part in enumerate(annex.get("parts", []), 1):
            yield f"{annex['id']}.part{n}.trailing_text", part.get("trailing_text")
            for item in part.get("items", []):
                yield from node_fields(item)
            for table in part.get("tables", []):
                yield f"{table['id']}.caption", table.get("caption")
                yield f"{table['id']}.title", table.get("title")
                for k, note in enumerate(table.get("footnotes", []), 1):
                    yield f"{table['id']}.footnote{k}", note


def unserved_text(data, units):
    """(where, text) pairs of statutory text the units built for them do not contain."""
    owners = _build(data, "")[1]
    by_id = {}
    for u in units:
        by_id.setdefault(u["id"], []).append(" ".join(u["text"].split()))
    missing = []
    for where, text in _fields(data):
        text = " ".join((text or "").split())
        if _is_text(text) and not any(text in t for uid in owners.get(where, []) for t in by_id.get(uid, [])):
            missing.append((where, text))
    return missing


def ingest(ref, force=False):
    """Delegates to sources.ca.ingest. Network (GitHub), no browser; imported lazily."""
    from sources.ca.ingest import ingest as ca_ingest

    return ca_ingest(ref, force=force)
