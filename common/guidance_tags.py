"""Topic tags for guidance documents: the vocabulary, the record a document declares, and the coverage check.

A guidance document in a source registry (sources/<publisher>/documents/) may declare
`tags=GuidanceTags(...)`. Every id must be in `guidance_vocabulary.json` (a test enforces it) and a tagged
document carries a `source_note` saying where in the document the tags were read from. Untagged documents are
allowed for now; `untagged()` lists them (`python -m common.guidance_tags untagged`).
"""

import json
from dataclasses import dataclass
from pathlib import Path

FACETS = ("instruments", "firm_types", "topics")
VOCABULARY_PATH = Path(__file__).with_name("guidance_vocabulary.json")


@dataclass(frozen=True)
class GuidanceTags:
    instruments: tuple[str, ...] = ()
    firm_types: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    # which part of the document the tags were read from (contents, scope chapter, title page ...)
    source_note: str = ""
    # one plain line: what the document covers and who it is for (shown by the gateway's `catalogue`)
    about: str = ""


def vocabulary() -> dict[str, dict]:
    data = json.loads(VOCABULARY_PATH.read_text(encoding="utf-8"))
    return {facet: data[facet] for facet in FACETS}


def as_block(tags: "GuidanceTags | None") -> dict:
    """The `document.tags` block of an output file: always present, empty lists when untagged."""
    tags = tags or GuidanceTags()
    block = {facet: list(getattr(tags, facet)) for facet in FACETS}
    if tags.source_note:
        block["source_note"] = tags.source_note
    if tags.about:
        block["about"] = tags.about
    return block


def problems(tags: "GuidanceTags | None") -> list[str]:
    if tags is None:
        return []
    vocab, found = vocabulary(), []
    for facet in FACETS:
        values = getattr(tags, facet)
        found += [f"{facet}: {v!r} is not in the vocabulary" for v in values if v not in vocab[facet]]
        if len(set(values)) != len(values):
            found.append(f"{facet}: repeated tag")
    if any(getattr(tags, f) for f in FACETS) and not tags.source_note.strip():
        found.append("tagged without a source_note")
    if any(getattr(tags, f) for f in FACETS) and not tags.about.strip():
        found.append("tagged without an about line")
    return found


def write_vocabulary(output_dir) -> Path:
    """Copy the vocabulary beside the guidance outputs (`<output_dir>/guidance/vocabulary.json`), so a reader of
    `document.tags` (lex-hub) has the allowed words, and what they mean, from the export alone. Called by the regen step."""
    target = Path(output_dir) / "guidance" / "vocabulary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(VOCABULARY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return target


def registries() -> dict:
    """{publisher: DOCUMENTS} for the four guidance sources."""
    from sources.eba.documents import DOCUMENTS as eba
    from sources.esma.documents import DOCUMENTS as esma
    from sources.fca_guidance.documents import DOCUMENTS as fca
    from sources.jmlsg.documents import DOCUMENTS as jmlsg
    return {"eba": eba, "esma": esma, "fca": fca, "jmlsg": jmlsg}


def untagged() -> list[tuple[str, str]]:
    """[(publisher, reference)] of every registered guidance document with no tag in any facet."""
    return [(pub, doc.reference) for pub, docs in registries().items() for doc in docs.values()
            if not any(getattr(doc.tags, f) for f in FACETS if doc.tags)]


if __name__ == "__main__":
    import sys
    if sys.argv[1:] != ["untagged"]:
        raise SystemExit("usage: python -m common.guidance_tags untagged")
    rows = untagged()
    for pub, ref in rows:
        print(f"{pub}\t{ref}")
    print(f"{len(rows)} untagged")
