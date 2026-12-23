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
import logging
from datetime import date as _date

from common.atomic import kept_existing, write_json_atomic
from common.fetching import check_docx, validate_cached
from common.paths import OUTPUT_DIR
from sources.au import fetch, resolve as au_resolve
from sources.au import volumes as au_volumes
from sources.au.export import to_json, write_json
from sources.au.invariants import check_au_document

AU_OUTPUT_DIR = OUTPUT_DIR / "au"
FAILED_DIR = AU_OUTPUT_DIR / "_failed"
log = logging.getLogger(__name__)
# An undated title id means "the latest compilation". The title row chosen at first ingest is reused, without
# asking the Register again, until it is this many days old; then the Register is asked once more.
STALE_DAYS = 7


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
        "fetched_at": _date.today().isoformat(),
    }


def age_days(meta: dict, today: _date | None = None) -> int | None:
    """Days since the title row in `meta` was read from the Register; None when it was never recorded."""
    try:
        return ((today or _date.today()) - _date.fromisoformat(meta["fetched_at"])).days
    except (KeyError, TypeError, ValueError):
        return None


def _fresh(meta: dict) -> bool:
    age = age_days(meta)
    return age is not None and age <= STALE_DAYS


def _with_freshness(result: dict, meta: dict, dated: bool, stale_because: str | None = None) -> dict:
    """An undated ingest names "the latest compilation" as of `fetched_at`: say how old that is."""
    if dated:
        return result
    age = age_days(meta)
    result = {**result, "age_days": age}
    if stale_because:
        result["stale"] = True
        result["hint"] = (
            f"the Register could not be reached ({stale_because}), so the cached compilation, chosen "
            f"{'at an unrecorded time' if age is None else f'{age} day(s) ago'}, was used; it may not be the latest. "
            "Ingest again when the Register is reachable"
        )
    elif age:
        result["hint"] = (
            f"the latest compilation was chosen {age} day(s) ago and the Register may have a newer one; ingest "
            f"with force to look again now (it is looked up again by itself once older than {STALE_DAYS} days)"
        )
    return result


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
        log.exception("au ingest: %s failed", slug)
        return _error(f"{type(error).__name__}: {error}", slug)
    if problems:
        FAILED_DIR.mkdir(parents=True, exist_ok=True)
        out = FAILED_DIR / f"{slug}.json"
        write_json(data, out)
        return {"status": "gate_failed", "id": slug, "path": str(out), "error": "; ".join(problems[:20]),
                **kept_existing(AU_OUTPUT_DIR, slug)}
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

    fallback = None  # (slug, paths, meta) of a cached compilation that may be used if the Register cannot be reached
    if ref.kind == "title_id" and not force:
        slug = au_resolve.slug_for(ref.value, ref.date)
        mp = meta_path(slug)
        if mp.exists():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except ValueError:
                meta = None  # a half-written or corrupt record is not trusted: look the title up again
            dated = ref.date is not None  # a dated version is a fixed compilation and never goes stale
            paths = docx_paths(meta) if meta is not None else []
            if meta is not None and all(p.exists() for p in paths):
                try:
                    for path in paths:
                        validate_cached(path, check_docx, fetch.AuBadPayload)
                except fetch.AuBadPayload as error:
                    if dated or _fresh(meta):
                        return _error(error, slug, "fetch_failed")
                else:
                    if dated or _fresh(meta):
                        return _with_freshness(ingest_files(slug, paths, meta), meta, dated)
                    fallback = (slug, paths, meta)

    def _use_stale(error):
        """The Register cannot be reached: serve the cached compilation, say how old it is."""
        slug, paths, meta = fallback
        result = _with_freshness(ingest_files(slug, paths, meta), meta, False, stale_because=str(error))
        return result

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
    except (fetch.AuServerError, fetch.AuRateLimited) as error:  # a network failure, not a bad answer
        return _use_stale(error) if fallback else _error(error, status="fetch_failed")
    except fetch.AuApiError as error:
        return _error(error, status="fetch_failed")

    try:
        paths = [fetch.fetch_files(row, force=force, want_pdf=resolved.version.volumes == 1)[0]
                 for row in resolved.version.word]
    except fetch.AuNotFound as error:
        return _error(error, resolved.slug, "not_found")
    except (fetch.AuServerError, fetch.AuRateLimited) as error:
        return _use_stale(error) if fallback else _error(error, resolved.slug, "fetch_failed")
    except fetch.AuApiError as error:
        return _error(error, resolved.slug, "fetch_failed")

    meta = build_meta(resolved)
    write_json_atomic(meta_path(resolved.slug), meta, sort_keys=True)
    return _with_freshness(ingest_files(resolved.slug, paths, meta), meta, resolved.requested_date is not None)
