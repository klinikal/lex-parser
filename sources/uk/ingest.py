"""Public entry point: resolve a UK legislation reference, fetch, parse, write.

Mirrors sources.eu.ingest, including its convention of returning a status
dict rather than raising — the caller is usually an agent that needs to
report a failure, not crash on one.
"""

import logging

from common.atomic import kept_existing, write_gated_json
from sources.uk.invariants import check_uk_document
from common.paths import OUTPUT_DIR
from sources.uk.clml import load
from sources.uk.export import to_json
from sources.uk.fetch import FetchFailed, FetchNotFound, fetch
from sources.uk.resolve import UnresolvableReference, resolve

UK_OUTPUT_DIR = OUTPUT_DIR / "uk"
log = logging.getLogger(__name__)


def _error(message, doc_id=None):
    return {"status": "error", "id": doc_id, "path": None, "error": str(message)}


def ingest(reference: str, force: bool = False, date: str | None = None) -> dict:
    try:
        _url, slug = resolve(reference, date)
    except UnresolvableReference as error:
        return _error(error)

    doc_id = slug.replace("-", "/", 2)

    try:
        xml_path = fetch(reference, force=force, date=date)
    except FetchNotFound as error:
        return {"status": "not_found", "id": doc_id, "path": None, "error": str(error)}
    except FetchFailed as error:
        return {"status": "fetch_failed", "id": doc_id, "path": None, "error": str(error)}

    try:
        data = to_json(xml_path)
    except Exception as error:
        log.exception("uk ingest: parsing %s failed", xml_path)
        return _error(f"{type(error).__name__}: {error}", doc_id)

    if "@" in slug:
        # Never record text as a dated version unless the source says it is
        # one: a redirect to the current text would otherwise pass silently.
        requested = slug.split("@", 1)[1]
        if not data["document"]["source_url"].endswith("/" + requested):
            return _error(
                f"asked for the {requested} version but the source identifies itself "
                f"as {data['document']['source_url']!r}",
                doc_id,
            )
        data["document"]["requested_date"] = requested

    # The gate runs first. A parse that passes is written to output/uk/ (what the gateway serves); one that
    # fails goes to output/uk/_failed/ for inspection and an existing good file is left as it was, so an
    # incomplete re-parse can never replace a complete one.
    try:
        problems = check_uk_document(load(xml_path), data)
    except Exception as error:
        log.exception("uk ingest: gate on %s raised", xml_path)
        return _error(f"{type(error).__name__}: {error}", doc_id)
    try:
        out_path = write_gated_json(UK_OUTPUT_DIR, slug, data, problems)
    except OSError as error:
        log.exception("uk ingest: writing %s failed", slug)
        return _error(f"could not write the output: {type(error).__name__}: {error}", doc_id)
    if problems:
        return {
            "status": "gate_failed",
            "id": doc_id,
            "path": str(out_path),
            "error": "; ".join(problems),
            **kept_existing(UK_OUTPUT_DIR, slug),
        }

    return {"status": "ok", "id": doc_id, "path": str(out_path), "error": None}
