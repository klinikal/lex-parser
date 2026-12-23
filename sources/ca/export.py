"""Assemble a parsed Canadian Act or regulation into the shared JSON shape.

Same top-level keys as sources.uk.export (`recitals` present but empty) plus
`headings`: the Body's <Heading> elements (Parts, Divisions), each recording
the article that follows it.
"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from common.atomic import write_text_atomic
from common.tagging import tag_usages
from sources.ca.fetch import read_meta
from sources.ca.laws import Parser, load
from sources.ca.resolve import REPO_URL, document_id_for_stem, laws_url

LICENCE = "Open Government Licence - Canada"
LICENCE_URL = "https://open.canada.ca/en/open-government-licence-canada"
ATTRIBUTION = (
    "Contains information licensed under the Open Government Licence - Canada. "
    "Source: Department of Justice Canada, Consolidated Acts and Regulations (laws-lois-xml). "
    "This is not an official copy; the official versions are published by the Department of Justice."
)


def _drop_empty_interstitial(tree):
    """`interstitial` exists only where text interrupts a list; elsewhere the key is left out."""
    if isinstance(tree, dict):
        if tree.get("interstitial") == []:
            del tree["interstitial"]
        for value in tree.values():
            _drop_empty_interstitial(value)
    elif isinstance(tree, list):
        for value in tree:
            _drop_empty_interstitial(value)
    return tree


def to_json(xml_path) -> dict:
    xml_path = Path(xml_path)
    root = load(xml_path)
    parsed = Parser(root).parse()
    articles, annexes = parsed["articles"], parsed["annexes"]
    # A repealed definition stays in the glossary (with its status) but is not a term in force: it tags nothing.
    in_force = [d for d in parsed["definitions"] if not d.status]
    _recitals, articles, annexes = tag_usages([], articles, annexes, in_force)

    meta = parsed["metadata"]
    source = read_meta(xml_path)
    document_id = document_id_for_stem(xml_path.stem)
    folder = "acts" if meta["type"] == "act" else "regulations"
    meta.update(
        {
            "id": document_id,
            "source_url": laws_url(meta["type"], document_id),
            "source_repository": source.get("repository", REPO_URL),
            "source_commit": source.get("commit", ""),
            "source_path": source.get("path", f"eng/{folder}/{xml_path.name}"),
            "source_sha256": source.get("sha256", ""),
            "licence": LICENCE,
            "licence_url": LICENCE_URL,
            "attribution": ATTRIBUTION,
            # French is equally authoritative and is not ingested (yet).
            "authoritative_languages": ["en", "fr"],
            "language_ingested": "en",
        }
    )
    return {
        "document": meta,
        "preliminary": parsed["preliminary"],
        "headings": parsed["headings"],
        "recitals": [],
        "articles": _drop_empty_interstitial([asdict(a) for a in articles]),
        "annexes": _drop_empty_interstitial([asdict(a) for a in annexes]),
        "definitions": [asdict(d) for d in parsed["definitions"]],
    }


if __name__ == "__main__":
    text = json.dumps(to_json(sys.argv[1]), indent=2, ensure_ascii=False)
    if len(sys.argv) > 2:
        write_text_atomic(sys.argv[2], text)
    else:
        print(text)
