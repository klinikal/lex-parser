"""Assemble a parsed Australian document into the shared JSON shape.

Same top-level keys as sources/uk/export.py (`document`, `preliminary`,
`recitals` (always empty), `articles`, `annexes`, `definitions`) plus the
Australian ones: `outline` (every heading, provision and schedule item in
document order, the order the gate checks) and `exclusions` inside `document`
(what the gate was allowed to ignore, counted).

`to_json(docx_path, meta)` is a pure function of the .docx and its stored
metadata, so regeneration is byte-identical.
"""

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

from sources.au import apra, endnotes, opc
from sources.au.definitions import extract_definitions
from sources.au import volumes as au_volumes
from sources.au.invariants import advisories

LICENCE = (
    "Source: Federal Register of Legislation (Office of Parliamentary Counsel), https://www.legislation.gov.au. "
    "Reuse terms are on the Register's copyright and data-reuse pages; they are not machine-readable and have "
    "NOT been verified by this project. Nothing downloaded or generated is committed to the repository."
)


def family(doc) -> str:
    for p in doc.paragraphs():
        if p.style and p.style.startswith("ActHead"):
            return "opc"
    return "apra"


def document_block(meta: dict, fam: str, noun: str, stats: dict, history: dict | None, docx_sha: str) -> dict:
    title, version = meta["title"], meta["version"]
    register_id = version["register_id"]
    return {
        "jurisdiction": "au",
        "language": "en",
        "title_id": title["id"],
        "title": title["name"],
        "collection": title.get("collection"),
        "status": title.get("status"),
        # An amendment that has commenced but is not in any compilation yet: the
        # compilation read here is then NOT the law in force today.
        "has_commenced_unincorporated_amendments": bool(title.get("hasCommencedUnincorporatedAmendments")),
        "register_id": register_id,
        "compilation_number": version["compilation_number"],
        "start": version["start"],
        "rectification_version": version["rectification"],
        "volumes": version["volumes"],
        # The Word rendering is what is parsed; the Register authorises the PDF of the same
        # registerId. `authoritative` is true only when the parsed Word file is itself authorised.
        "is_authorised": version["is_authorised"],
        "pdf_is_authorised": version["pdf_is_authorised"],
        "authoritative": version["is_authorised"],
        "requested_date": meta.get("requested_date"),
        "source_url": f"https://www.legislation.gov.au/Details/{register_id}",
        "family": fam,
        "unit_noun": noun,
        "docx_sha256": docx_sha,
        "licence": LICENCE,
        "exclusions": stats,
        "amendment_history": history,
    }


def to_json(docx_path, meta: dict, loaded=None) -> dict:
    """`docx_path` is one file, or the list of a multi-volume compilation's files in volume order.
    `loaded` is the result of `au_volumes.load(paths)` when the caller already holds it (the gate needs it too)."""
    paths = [Path(p) for p in (docx_path if isinstance(docx_path, (list, tuple)) else [docx_path])]
    doc, _volumes, report = loaded or au_volumes.load(paths)
    fam = family(doc)
    collection = meta["title"].get("collection")
    parsed = opc.parse(doc, collection) if fam == "opc" else apra.parse(doc, collection)
    noun = parsed.articles[0].type if parsed.articles else "section"
    history = endnotes.attach(doc, parsed.articles) if fam == "opc" else None
    definitions = extract_definitions(parsed.articles, parsed.annexes)
    articles = [asdict(a) for a in parsed.articles]
    annexes = [asdict(a) for a in parsed.annexes]
    sha = hashlib.sha256(b"".join(hashlib.sha256(p.read_bytes()).digest() for p in paths)).hexdigest() \
        if len(paths) > 1 else hashlib.sha256(paths[0].read_bytes()).hexdigest()
    document = document_block(meta, fam, noun, parsed.stats, history, sha)
    if report is not None:
        document["volume_detail"] = report
    document["advisories"] = advisories({"document": document, "articles": articles, "annexes": annexes})
    return {
        "document": document,
        "preliminary": parsed.preliminary,
        "recitals": [],
        "outline": [_plain(e) for e in parsed.outline],
        "articles": articles,
        "annexes": annexes,
        "definitions": [asdict(d) for d in definitions],
        "explanatory_notes": [],
    }


def _plain(entry: dict) -> dict:
    out = dict(entry)
    if "notes" in out:
        out["notes"] = [asdict(n) if hasattr(n, "__dataclass_fields__") else n for n in out["notes"]]
    return out


def write_json(data: dict, path) -> None:
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    meta = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    text = json.dumps(to_json(sys.argv[1], meta), indent=2, ensure_ascii=False)
    print(text)
