"""Public entry point: resolve a Federal Register reference, fetch, parse, gate, write.

Mirrors sources.uk.ingest, including its convention of returning a status dict
rather than raising. Differences that matter:

* A document that FAILS the gate is not written to the output directory the
  gateway reads (it would be served as if it were sound). It is written under
  `output/au/_failed/` for inspection and the status is "gate_failed".
* A compilation split over several volumes is fetched whole and read as one document
  (sources/au/volumes.py); a volume the API lists but that cannot be fetched fails the
  ingest ("fetch_failed"), it never yields a shorter document.
* Everything needed to regenerate offline (the title row, the chosen version)
  is stored beside the .docx as `<slug>.meta.json`, so `scripts/regen_au_outputs.py`
  needs no network and is a pure function of files on disk.
"""

import json

from common.paths import OUTPUT_DIR
from sources.au import fetch, resolve as au_resolve
from sources.au import volumes as au_volumes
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
            "docx_volumes": [fetch.cache_stem(r) for r in version.word] if version.volumes > 1 else None,
        },
        "requested_date": resolved.requested_date,
    }


def _error(message, doc_id=None, status="error"):
    return {"status": status, "id": doc_id, "path": None, "error": str(message)}


def docx_paths(meta: dict) -> list:
    stems = meta["version"].get("docx_volumes") or [meta["version"]["docx"]]
    return [fetch.AU_SOURCE_DIR / f"{stem}.docx" for stem in stems]


def ingest_files(slug: str, docx_path, meta: dict) -> dict:
    """Parse, gate and write one document from files already on disk (`docx_path`: one path or all volumes)."""
    paths = list(docx_path) if isinstance(docx_path, (list, tuple)) else [docx_path]
    try:
        loaded = au_volumes.load(paths)  # shared with the gate: conversion must not mutate the loaded Docx
        data = to_json(paths, meta, loaded)
        doc, vols, _ = loaded
        problems = check_au_document(doc, data, vols)
    except Exception as error:
        return _error(f"{type(error).__name__}: {error}", slug)
    if problems:
        FAILED_DIR.mkdir(parents=True, exist_ok=True)
        out = FAILED_DIR / f"{slug}.json"
        write_json(data, out)
        return {"status": "gate_failed", "id": slug, "path": str(out), "error": "; ".join(problems[:20])}
    AU_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (FAILED_DIR / f"{slug}.json").unlink(missing_ok=True)  # a stale failure must not outlive the fix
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
            paths = docx_paths(meta)
            if all(p.exists() for p in paths):
                return ingest_files(slug, paths, meta)

    try:
        resolved = au_resolve.resolve(reference, date)
    except au_resolve.AmbiguousReference as error:
        return _error(error)
    except au_resolve.UnresolvableReference as error:
        return _error(error)
    except au_resolve.MissingVolume as error:
        return _error(error, status="fetch_failed")
    except fetch.AuNotFound as error:
        return _error(error, status="not_found")
    except fetch.AuApiError as error:
        return _error(error, status="fetch_failed")

    try:
        paths = [fetch.fetch_files(row, force=force, want_pdf=resolved.version.volumes == 1)[0]
                 for row in resolved.version.word]
    except fetch.AuNotFound as error:
        return _error(error, resolved.slug, "not_found")
    except fetch.AuApiError as error:
        return _error(error, resolved.slug, "fetch_failed")

    meta = build_meta(resolved)
    fetch.AU_SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    meta_path(resolved.slug).write_text(json.dumps(meta, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return ingest_files(resolved.slug, paths, meta)
