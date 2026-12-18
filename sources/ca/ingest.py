"""Public entry point: resolve a Canadian federal-law reference, fetch, parse, write.

Returns a status dict rather than raising, like sources.uk.ingest. The JSON
is written even when the invariants find problems (status "incomplete") so
that whoever investigates can see what was produced.
"""

import json

from common.invariants import check_ca_document
from common.paths import OUTPUT_DIR
from sources.ca.export import to_json
from sources.ca.fetch import FetchFailed, FetchNotFound, fetch
from sources.ca.laws import load
from sources.ca.resolve import UnresolvableReference, resolve, stem

CA_OUTPUT_DIR = OUTPUT_DIR / "ca"


def _error(message, doc_id=None):
    return {"status": "error", "id": doc_id, "path": None, "error": str(message)}


def write_document(xml_path, doc_id):
    """Parse one cached XML file, write output/ca/<stem>.json, return the ingest result."""
    data = to_json(xml_path)
    CA_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CA_OUTPUT_DIR / f"{stem(doc_id)}.json"
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    problems = check_ca_document(load(xml_path), data)
    commit = data["document"].get("source_commit", "")
    if problems:
        return {"status": "incomplete", "id": doc_id, "path": str(out_path), "commit": commit,
                "error": "; ".join(problems)}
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
        return _error(f"{type(error).__name__}: {error}", doc_id)
