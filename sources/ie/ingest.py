"""Public entry point: resolve an Irish legislation reference, fetch, parse, gate, write.

Returns a status dict rather than raising, like sources.uk.ingest: the caller is usually an agent
that has to report a failure, not crash on one.
"""

import logging

from common.atomic import kept_existing, write_gated_json
from common.paths import OUTPUT_DIR
from sources.ie.export import source_name, to_json
from sources.ie.fetch import FetchFailed, FetchNotFound, fetch
from sources.ie.invariants import check_ie_document
from sources.ie.resolve import UnresolvableReference, resolve

IE_OUTPUT_DIR = OUTPUT_DIR / "ie"
log = logging.getLogger(__name__)


def _error(message, doc_id=None):
    return {"status": "error", "id": doc_id, "path": None, "error": str(message)}


def write_document(source_path, slug) -> tuple[dict, list[str], str]:
    """Parse one cached source, gate it, write output/ie/<slug>.json when the gate passes. A failing parse is
    written to output/ie/_failed/<slug>.json instead (not served) and any existing good file is left alone.
    Returns (data, problems, path)."""
    data = to_json(source_path)
    notes: list[str] = []
    problems = check_ie_document(source_path, data, notes=notes)
    if notes:
        data["parse_notes"]["pdf_differences"] = notes
    return data, problems, str(write_gated_json(IE_OUTPUT_DIR, slug, data, problems))


def ingest(reference: str, force: bool = False) -> dict:
    try:
        ref = resolve(reference)
    except UnresolvableReference as error:
        return _error(error)
    doc_id = ref.id + ("@enacted" if ref.version == "enacted" else "")
    try:
        source_path = fetch(ref, force=force)
    except FetchNotFound as error:
        return {"status": "not_found", "id": doc_id, "path": None, "error": str(error)}
    except FetchFailed as error:
        return {"status": "fetch_failed", "id": doc_id, "path": None, "error": str(error)}
    try:
        source_name(source_path)
        data, problems, path = write_document(source_path, ref.slug)
    except Exception as error:
        log.exception("ie ingest: %s failed", doc_id)
        return _error(f"{type(error).__name__}: {error}", doc_id)
    if problems:
        return {"status": "gate_failed", "id": doc_id, "path": path, "error": "; ".join(problems),
                **kept_existing(IE_OUTPUT_DIR, ref.slug)}
    return {"status": "ok", "id": doc_id, "path": path, "error": None}
