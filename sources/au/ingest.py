"""Public entry point: resolve a Federal Register reference, fetch, parse, gate, write.

Mirrors sources.uk.ingest, including its convention of returning a status dict
rather than raising. Differences that matter:

* A document that FAILS the gate is not written to the output directory the
  gateway reads (it would be served as if it were sound). It is written under
  `output/au/_failed/` for inspection and the status is "gate_failed".
* A compilation split over several volumes is refused with status
  "unsupported" and a message that says so; it is never reduced to volume 1.
* Everything needed to regenerate offline (the title row, the chosen version)
  is stored beside the .docx as `<slug>.meta.json`, so `scripts/regen_au_outputs.py`
  needs no network and is a pure function of files on disk.
"""

import json

from common.paths import OUTPUT_DIR
from sources.au import fetch, resolve as au_resolve
from sources.au.docx import read
from sources.au.export import to_json, write_json
from sources.au.invariants import check_au_document

AU_OUTPUT_DIR = OUTPUT_DIR / "au"
FAILED_DIR = AU_OUTPUT_DIR / "_failed"


def meta_path(slug: str):
    return fetch.AU_SOURCE_DIR / f"{slug}.meta.json"


def build_meta(resolved) -> dict:
    title, version = resolved.title, resolved.version
    return {
        "title": {
            k: title.get(k)
            for k in ("id", "name", "collection", "status", "hasCommencedUnincorporatedAmendments", "makingDate")
        },
        "version": {
            "register_id": version.register_id,
            "compilation_number": version.compilation_number,
            "start": version.start,
            "rectification": version.rectification,
            "volumes": version.volumes,
            "is_authorised": version.is_authorised,
            "pdf_is_authorised": version.pdf_is_authorised,
            "docx": fetch.cache_stem(version.word[0]),
        },
        "requested_date": resolved.requested_date,
    }


def _error(message, doc_id=None, status="error"):
    return {"status": status, "id": doc_id, "path": None, "error": str(message)}


def ingest_files(slug: str, docx_path, meta: dict) -> dict:
    """Parse, gate and write one document from files already on disk."""
    try:
        data = to_json(docx_path, meta)
        problems = check_au_document(read(docx_path), data)
    except Exception as error:
        return _error(f"{type(error).__name__}: {error}", slug)
    if problems:
        FAILED_DIR.mkdir(parents=True, exist_ok=True)
        out = FAILED_DIR / f"{slug}.json"
        write_json(data, out)
        return {"status": "gate_failed", "id": slug, "path": str(out), "error": "; ".join(problems[:20])}
    AU_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = AU_OUTPUT_DIR / f"{slug}.json"
    write_json(data, out)
    return {"status": "ok", "id": slug, "path": str(out), "error": None}


def ingest(reference: str, force: bool = False, date: str | None = None) -> dict:
    try:
        ref = au_resolve.parse_reference(reference, date)
    except au_resolve.UnresolvableReference as error:
        return _error(error)

    if ref.kind == "title_id" and not force:
        slug = au_resolve.slug_for(ref.value, ref.date)
        mp = meta_path(slug)
        if mp.exists():
            meta = json.loads(mp.read_text(encoding="utf-8"))
            docx_path = fetch.AU_SOURCE_DIR / f"{meta['version']['docx']}.docx"
            if docx_path.exists():
                return ingest_files(slug, docx_path, meta)

    try:
        resolved = au_resolve.resolve(reference, date)
    except au_resolve.AmbiguousReference as error:
        return _error(error)
    except au_resolve.UnresolvableReference as error:
        return _error(error)
    except au_resolve.MultiVolumeUnsupported as error:
        return _error(error, status="unsupported")
    except fetch.AuNotFound as error:
        return _error(error, status="not_found")
    except fetch.AuApiError as error:
        return _error(error, status="fetch_failed")

    try:
        docx_path, _pdf = fetch.fetch_files(resolved.version.word[0], force=force)
    except fetch.AuNotFound as error:
        return _error(error, resolved.slug, "not_found")
    except fetch.AuApiError as error:
        return _error(error, resolved.slug, "fetch_failed")

    meta = build_meta(resolved)
    fetch.AU_SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    meta_path(resolved.slug).write_text(json.dumps(meta, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return ingest_files(resolved.slug, docx_path, meta)
