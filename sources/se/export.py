"""Assemble a mapped Swedish document into the shared JSON shape.

Same top-level keys as sources/uk/export.py so a consumer reading all four
jurisdictions needs no branch. `recitals` and `definitions` are always empty:
Swedish instruments have no recitals, and although statutes do define terms
("I denna lag avses med ..."), lagen.nu does not mark them up, so claiming a
glossary would mean inventing one. The `se` adapter therefore omits "define"
from its capabilities rather than returning a misleadingly empty answer.

`document` carries three things the other sources have no need for, all
required by the fact that this text is Swedish, third-party and unofficial:

    language      always "sv" -- so Swedish text can never be read as English
    authority     what this text is and is NOT (see sources/se/README.md)
    attribution   the licence obligations that travel with it
"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from sources.se.artifact import parse
from sources.se.nodes import deep_text

# The Riksdag's open data licence requires naming the source; lagen.nu derived
# the structure. Both travel with every document rather than living only in a
# README nobody reads at query time.
ATTRIBUTION = {
    "structure_derived_by": "lagen.nu (ferenda, BSD-2)",
    "text_source": "Regeringskansliet / Lagrummet, via lagen.nu",
    "riksdag_notice": "Sveriges riksdag is the source of Swedish open legislative data.",
}

AUTHORITY = {
    "official": False,
    "authentic": False,
    "note": (
        "Consolidated but NOT authentic text, with machine-derived structure. "
        "lagen.nu states its reformatter can introduce errors. The authentic "
        "text is the printed SFS, or the e-stamped PDF at "
        "svenskforfattningssamling.se for instruments from April 2018 onward."
    ),
}


def document_metadata(artifact, document_id):
    meta = artifact.get("metadata") or {}
    # Two metadata shapes in one corpus: agency regulations put fields at the
    # top of `metadata`, statutes nest them under `properties` as dcterms.
    # Reading only one silently produces untitled documents for half the corpus.
    props = meta.get("properties") or {}
    title = meta.get("title") or props.get("dcterms:title") or ""
    return {
        "id": document_id,
        "identifier": artifact.get("identifier") or meta.get("beteckning") or document_id,
        "title": title,
        # e.g. "SFS 2017:630 i lydelse enligt SFS 2026:1075" — which amendment
        # this consolidation runs to, i.e. how current the text actually is.
        "consolidated_to": props.get("dcterms:identifier") or "",
        "language": "sv",
        "kind": artifact.get("type") or "",
        "series": artifact.get("fs") or "sfs",
        "decided": meta.get("beslutsdatum"),
        "in_force": meta.get("ikrafttradandedatum"),
        "publisher": meta.get("publisher") or "",
        "source_url": artifact.get("source_url") or "",
        "uri": artifact.get("uri") or "",
        # Which statute empowers this regulation, and which instruments amend
        # it -- lagen.nu resolves both to URIs, giving the statute -> agency
        # rule chain for free.
        "empowered_by": meta.get("bemyndigande") or [],
        "amended_by": meta.get("andradAv") or [],
        "implements_eu": meta.get("genomfor") or [],
        # No official English exists for most Swedish law; when one does it is
        # a separate document with no provision-level alignment, so it is
        # recorded here rather than merged into the text. Never populated by
        # machine translation.
        "translations": [],
        "authority": AUTHORITY,
        "attribution": ATTRIBUTION,
    }


def to_json(artifact, document_id) -> dict:
    articles, annexes, extras = parse(artifact)
    preliminary = "\n\n".join(extras["preliminary"])
    return {
        "document": document_metadata(artifact, document_id),
        "preliminary": preliminary,
        # Swedish instruments have no recitals; the empty list keeps the
        # shared shape intact, exactly as sources/uk does.
        "recitals": [],
        "articles": [asdict(a) for a in articles],
        "annexes": [asdict(a) for a in annexes],
        "definitions": [],
        "explanatory_notes": _transitional(artifact),
        # Surfaced, not hidden: images with no text alternative are dropped,
        # the same content gap sources/eu records for 32024R1503.
        "graphics_omitted": extras["graphics_omitted"],
    }


def _transitional(artifact):
    """Transitional provisions (övergångsbestämmelser) ride on `amendments`,
    not on `structure`, so they are collected separately or they vanish."""
    notes = []
    for amendment in artifact.get("amendments") or []:
        for node in amendment.get("content") or []:
            text = deep_text(node)
            if text:
                notes.append(text)
    return "\n\n".join(notes)


if __name__ == "__main__":
    artifact = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    artifact = artifact.get("artifact", artifact)
    print(json.dumps(to_json(artifact, sys.argv[2]), indent=2, ensure_ascii=False)[:4000])
