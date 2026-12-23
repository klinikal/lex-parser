"""Public entry point: resolve a Dutch reference, fetch the toestand, parse, check, write.

Same convention as sources.uk.ingest: returns a status dict rather than raising.
`check_nl_document` runs on every ingest, reading the written file back through
the gateway adapter, and a failure makes the status "gate_failed": the JSON goes
to output/nl/_failed/ (not served, an existing good file untouched) so the loss
can be inspected.
"""

import logging

from common.atomic import kept_existing, write_gated_json
from sources.nl.invariants import check_nl_document
from common.paths import OUTPUT_DIR
from sources.nl import bwb, fetch, resolve
from sources.nl.export import to_json

NL_OUTPUT_DIR = OUTPUT_DIR / "nl"
log = logging.getLogger(__name__)


def _result(status, doc_id=None, path=None, error=None, **extra):
    return {"status": status, "id": doc_id, "path": path, "error": error, **extra}


def _freshness(slug):
    """For an undated request: how old the toestand behind the output is. Dated requests name a fixed day."""
    if "@" in slug:
        return {}
    age = fetch.cache_age_days(slug)
    if fetch.is_stale(slug):  # BWB could not be reached, so the stale cache stood in
        return {
            "stale": True,
            "age_days": age,
            "hint": f"BWB could not be reached, so the cached toestand ({'of unrecorded age' if age is None else f'{age} day(s) old'}) "
            "was used; it may be out of date. Ingest again when BWB is reachable",
        }
    if not age:
        return {"age_days": age}
    return {
        "age_days": age,
        "hint": f"the toestand was fetched {age} day(s) ago and BWB may have changed since; ingest with force "
        f"to fetch it again now (it is fetched again by itself once older than {fetch.STALE_DAYS} days)",
    }


def verify(xml_path, data):
    from gateway.adapters.nl import _build

    return check_nl_document(bwb.load(xml_path), data, _build(data, data["document"]["id"]))


def write_checked(xml_path, slug):
    """Parse a cached toestand, gate it, and write output/nl/<slug>.json if it passes (else
    output/nl/_failed/<slug>.json). Returns (path, data, problems)."""
    data = to_json(xml_path)
    problems = verify(xml_path, data)
    return write_gated_json(NL_OUTPUT_DIR, slug, data, problems), data, problems


def write(xml_path, slug):
    """write_checked without the problem list, for callers that run `verify` themselves: (path, data)."""
    path, data, _problems = write_checked(xml_path, slug)
    return path, data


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
        path, _data, problems = write_checked(xml_path, slug)
    except NotImplementedError as error:
        return _result("unsupported", slug, error=error)
    except Exception as error:
        log.exception("nl ingest: %s failed", slug)
        return _result("error", slug, error=f"{type(error).__name__}: {error}")
    if problems:
        return _result("gate_failed", slug, str(path), "; ".join(problems),
                       **kept_existing(NL_OUTPUT_DIR, slug), **_freshness(slug))
    return _result("ok", slug, str(path), **_freshness(slug))
