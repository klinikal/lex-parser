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

from common.tagging import tag_usages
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


def _key_repeated_ids(data, reserved):
    """Give every emitted unit a unique id. Real CLML sometimes reuses one id
    on two different elements (uksi/2011/99, uksi/2005/1529, ukpga/2007/3 ...);
    both are real text, so both are kept, and every occurrence after the first,
    in document order, is keyed "<id>-dup<n>". common.invariants maps that back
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


def to_json(xml_path) -> dict:
    root = load(xml_path)

    articles = parse_articles(root)
    annexes = parse_annexes(root)
    scopes = {}
    unextracted = []
    definitions = extract_definitions(root, scopes=scopes, unextracted=unextracted)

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
    _key_repeated_ids(data, source_ids(root))
    return data


if __name__ == "__main__":
    xml_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    text = json.dumps(to_json(xml_path), indent=2, ensure_ascii=False)
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"wrote {out_path}")
    else:
        print(text)
