"""Public entry point: resolve an Irish legislation reference, fetch, parse, gate, write.

Returns a status dict rather than raising, like sources.uk.ingest: the caller is usually an agent
that has to report a failure, not crash on one.
"""

import json

from common.paths import OUTPUT_DIR
from sources.ie.export import source_name, to_json
from sources.ie.fetch import FetchFailed, FetchNotFound, fetch
from sources.ie.invariants import check_ie_document
from sources.ie.resolve import UnresolvableReference, resolve

IE_OUTPUT_DIR = OUTPUT_DIR / "ie"


def _error(message, doc_id=None):
    return {"status": "error", "id": doc_id, "path": None, "error": str(message)}


def write_document(source_path, slug) -> tuple[dict, list[str], str]:
    """Parse one cached source, gate it, write output/ie/<slug>.json (always, even when the gate
    finds problems: an agent investigating an incomplete result needs to see what was produced).
    Returns (data, problems, path)."""
    data = to_json(source_path)
    notes: list[str] = []
    problems = check_ie_document(source_path, data, notes=notes)
    if notes:
        data["parse_notes"]["pdf_differences"] = notes
    IE_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = IE_OUTPUT_DIR / f"{slug}.json"
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data, problems, str(out_path)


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
        return _error(f"{type(error).__name__}: {error}", doc_id)
    if problems:
        return {"status": "incomplete", "id": doc_id, "path": path, "error": "; ".join(problems)}
    return {"status": "ok", "id": doc_id, "path": path, "error": None}
