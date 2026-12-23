"""Public entry point: resolve a Canadian federal-law reference, fetch, parse, write.

Returns a status dict rather than raising, like sources.uk.ingest. The gate runs
first: a document that passes is written to output/ca/; one that fails (status
"gate_failed") goes to output/ca/_failed/ for inspection, which the gateway does
not read, and an existing good file is left as it was.
"""

import logging

from common.atomic import kept_existing, write_gated_json
from sources.ca.invariants import check_ca_document
from common.paths import OUTPUT_DIR
from sources.ca.export import to_json
from sources.ca.fetch import FetchFailed, FetchNotFound, fetch
from sources.ca.laws import load
from sources.ca.resolve import UnresolvableReference, resolve, stem

CA_OUTPUT_DIR = OUTPUT_DIR / "ca"
log = logging.getLogger(__name__)


def _error(message, doc_id=None):
    return {"status": "error", "id": doc_id, "path": None, "error": str(message)}


def write_document(xml_path, doc_id):
    """Parse one cached XML file, gate it, write output/ca/<stem>.json if it passes, return the ingest result."""
    data = to_json(xml_path)
    problems = check_ca_document(load(xml_path), data)
    out_path = write_gated_json(CA_OUTPUT_DIR, stem(doc_id), data, problems)
    commit = data["document"].get("source_commit", "")
    if problems:
        return {"status": "gate_failed", "id": doc_id, "path": str(out_path), "commit": commit,
                "error": "; ".join(problems),
                **kept_existing(CA_OUTPUT_DIR, stem(doc_id))}
    return {"status": "ok", "id": doc_id, "path": str(out_path), "commit": commit, "error": None}


def ingest(reference: str, force: bool = False) -> dict:
    try:
        _kind, doc_id, _path, _pin = resolve(reference)
    except UnresolvableReference as error:
        return _error(error)
    try:
        xml_path = fetch(reference, force=force)
    except FetchNotFound as error:
        return {"status": "not_found", "id": doc_id, "path": None, "error": str(error)}
    except FetchFailed as error:
        return {"status": "fetch_failed", "id": doc_id, "path": None, "error": str(error)}
    try:
        return write_document(xml_path, doc_id)
    except Exception as error:  # a document shape the walker does not know raises NotImplementedError
        log.exception("ca ingest: %s failed", doc_id)
        return _error(f"{type(error).__name__}: {error}", doc_id)
