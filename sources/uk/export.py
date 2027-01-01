"""Assemble a parsed UK document into the shared JSON shape.

Mirrors sources.eu.export. The top-level keys are deliberately a superset of
the EU shape rather than a different shape: `recitals` is present but always
empty (UK legislation has none), so a consumer reading both jurisdictions
needs no branch. UK-specific context goes in `preliminary` and
`explanatory_notes`.
"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from common.atomic import write_text_atomic
from common.tagging import tag_usages
from sources.uk.amendments import build_commentary_index, pending_view
from sources.uk.clml import (
    dup_id,
    source_ids,
    document_metadata,
    load,
    parse_annexes,
    parse_articles,
    parse_explanatory_notes,
    parse_preliminary,
    quoted_text_ids,
)
from sources.uk.definitions import extract_definitions
from sources.uk.effects import attach_effects

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"


def _key_repeated_ids(data, reserved):
    """Give every emitted unit a unique id. Real CLML sometimes reuses one id
    on two different elements (uksi/2011/99, uksi/2005/1529, ukpga/2007/3 ...);
    both are real text, so both are kept, and every occurrence after the first,
    in document order, is keyed "<id>-dup<n>". sources.uk.invariants maps that back
    to the source id. An Article's only unnumbered Paragraph shares the
    Article's id by convention and is left alone.
    """
    used = set(reserved)  # never take an id the source document has

    def taken(node):
        return isinstance(node, dict) and node.get("id")

    def collect(node):
        if isinstance(node, dict):
            if taken(node):
                used.add(node["id"])
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)

    collect([data["articles"], data["annexes"]])
    seen = set()

    def visit(node, parent=None):  # parent: (source id, emitted id) of the enclosing Article
        if isinstance(node, dict):
            node_id = node.get("id")
            if isinstance(node_id, str) and node_id and any(
                k in node for k in ("text", "paragraphs", "parts", "type")
            ):
                if "points" in node and parent and node_id == parent[0]:
                    node["id"] = parent[1]  # the Article's own unnumbered Paragraph follows its Article
                elif node_id in seen:
                    n = 2
                    while dup_id(node_id, n) in used:
                        n += 1
                    node["id"] = dup_id(node_id, n)
                    used.add(node["id"])
                else:
                    seen.add(node_id)
            for key, value in node.items():
                visit(value, (node_id, node["id"]) if key == "paragraphs" else None)
        elif isinstance(node, list):
            for value in node:
                visit(value, parent)

    visit(data["articles"])
    visit(data["annexes"])


def _merge_pending(now, after):
    """Fill `pending_text` / `pending_title` / `status` on the units of `now` (parsed with the
    wording in force) from `after` (the same parse with every pending word substitution applied).
    Both parses walk the same source, so units pair by position; a difference in structure raises."""
    if isinstance(now, list):
        if not isinstance(after, list) or len(now) != len(after):
            raise ValueError(f"the pending view changed the number of units ({len(now)} vs {len(after)}: {[x.get('id') for x in now if isinstance(x, dict)][:3]})")
        for a, b in zip(now, after):
            _merge_pending(a, b)
        return
    if not isinstance(now, dict):
        return
    if now.get("id") != after.get("id"):
        raise ValueError(f"the pending view changed unit {now.get('id')!r} to {after.get('id')!r}")
    if "pending_text" in now:
        if after.get("trailing_text") != now.get("trailing_text"):
            raise ValueError(f"{now['id']}: a pending substitution in trailing_text is not modelled")
        if after.get("text") != now.get("text"):
            now["pending_text"] = after["text"]
        if "pending_title" in now and after.get("title") != now.get("title"):
            now["pending_title"] = after["title"]
        if now["pending_text"] or now.get("pending_title"):
            if now.get("status") not in ("", "amended_pending"):
                raise ValueError(f"{now['id']}: status {now['status']!r} together with a pending substitution")
            now["status"] = "amended_pending"
    for key, value in now.items():
        if key not in ("amendments", "terms_used") and isinstance(value, (list, dict)) and key in after:
            _merge_pending(value, after[key])


def _merge_pending_definitions(now, after):
    """A term defined only by a pending replacement is not in force, so it has no entry of its own:
    it shows in the `pending_text` of the entry it is defined beside."""
    later = {(d.citation_id, d.term): d.text for d in after}
    for entry in now:
        text = later.get((entry["citation_id"], entry["term"]))
        if text is not None and text != entry["text"]:
            entry["pending_text"], entry["status"] = text, "amended_pending"


def _unresolved_commentary_refs(root) -> list[dict]:
    """Tolerated dangling CommentaryRefs (see amendments._dangling_nested_refs), one entry per
    wrapper: the ref the publisher gave and the nearest id-bearing source element it sits in."""
    refs = build_commentary_index(root).dangling_nested
    if not refs:
        return []
    found = []

    def walk(element, owner):
        owner = element.get("id") or owner
        if element.tag in (f"{NS}Addition", f"{NS}Substitution", f"{NS}Repeal") and element.get("CommentaryRef") in refs:
            found.append({"ref": element.get("CommentaryRef"), "id": owner or ""})
        for child in element:
            walk(child, owner)

    walk(root, "")
    return found


def to_json(xml_path, as_at=None) -> dict:
    """Parse one cached document. A dated version (`<slug>@<date>.xml`) has its unapplied effects judged on
    its own date, whatever `as_at` says; any other document on `as_at` (default today)."""
    root = load(xml_path)

    articles = parse_articles(root)
    annexes = parse_annexes(root)
    scopes = {}
    unextracted = []
    definitions = extract_definitions(root, scopes=scopes, unextracted=unextracted)
    pending_articles = pending_annexes = pending_definitions = None
    if any(r.get("RetainText") == "true" and r.get("SubstitutionRef") for r in root.iter(f"{NS}Repeal")):
        with pending_view("after"):  # every pending word substitution applied
            pending_articles = [asdict(a) for a in parse_articles(root)]
            pending_annexes = [asdict(a) for a in parse_annexes(root)]
            pending_definitions = extract_definitions(root)

    # UK has no recitals; the empty list keeps the shared shape intact.
    recitals, articles, annexes = tag_usages(
        [], articles, annexes, definitions, scopes=scopes, untagged=quoted_text_ids(root)
    )

    data = {
        "document": document_metadata(root),
        "preliminary": parse_preliminary(root),
        "recitals": [asdict(r) for r in recitals],
        "articles": [asdict(a) for a in articles],
        "annexes": [asdict(a) for a in annexes],
        "definitions": [asdict(d) for d in definitions],
        "unextracted_definitions": unextracted,
        "explanatory_notes": parse_explanatory_notes(root),
    }
    unresolved = _unresolved_commentary_refs(root)
    if unresolved:  # present only when the source has the oddity, so no other document's output changes
        data["unresolved_commentary_refs"] = unresolved
    if pending_articles is not None:
        _merge_pending(data["articles"], pending_articles)
        _merge_pending(data["annexes"], pending_annexes)
        _merge_pending_definitions(data["definitions"], pending_definitions)
    _key_repeated_ids(data, source_ids(root))
    version_date = Path(xml_path).stem.partition("@")[2] or None
    attach_effects(data, root, as_at, version_date)  # after id keying: effects name the source's ids, matched on first occurrence
    return data


if __name__ == "__main__":
    xml_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    text = json.dumps(to_json(xml_path), indent=2, ensure_ascii=False)
    if out_path:
        write_text_atomic(out_path, text)
        print(f"wrote {out_path}")
    else:
        print(text)
