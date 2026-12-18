"""Public entry point: resolve a Dutch reference, fetch the toestand, parse, check, write.

Same convention as sources.uk.ingest: returns a status dict rather than raising.
`check_nl_document` runs on every ingest, reading the written file back through
the gateway adapter, and a failure makes the status "incomplete" (the JSON is
still written so the loss can be inspected).
"""

import json

from common.invariants import check_nl_document
from common.paths import OUTPUT_DIR
from sources.nl import bwb, fetch, resolve
from sources.nl.export import to_json

NL_OUTPUT_DIR = OUTPUT_DIR / "nl"


def _result(status, doc_id=None, path=None, error=None):
    return {"status": status, "id": doc_id, "path": path, "error": error}


def verify(xml_path, data):
    from gateway.adapters.nl import _build

    return check_nl_document(bwb.load(xml_path), data, _build(data, data["document"]["id"]))


def write(xml_path, slug):
    """Parse a cached toestand and write output/nl/<slug>.json; returns (path, data)."""
    data = to_json(xml_path)
    NL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = NL_OUTPUT_DIR / f"{slug}.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return out, data


def ingest(reference, force=False, date=None):
    try:
        try:
            bwbr, slug, _pin = resolve.resolve(reference, date)
        except resolve.UnresolvableReference:
            bwbr = fetch.lookup_name(reference.strip())
            _b, slug, _pin = resolve.resolve(bwbr, date)
    except resolve.UnresolvableReference as error:
        return _result("error", error=error)
    except fetch.FetchNotFound as error:
        return _result("not_found", error=error)
    except fetch.FetchFailed as error:
        return _result("fetch_failed", error=error)
    try:
        xml_path = fetch.fetch(bwbr if "@" not in slug else slug, force=force, date=date)
    except fetch.FetchNotFound as error:
        return _result("not_found", slug, error=error)
    except fetch.FetchFailed as error:
        return _result("fetch_failed", slug, error=error)
    try:
        path, data = write(xml_path, slug)
    except NotImplementedError as error:
        return _result("unsupported", slug, error=error)
    except Exception as error:
        return _result("error", slug, error=f"{type(error).__name__}: {error}")
    problems = verify(xml_path, data)
    if problems:
        return _result("incomplete", slug, str(path), "; ".join(problems))
    return _result("ok", slug, str(path))
