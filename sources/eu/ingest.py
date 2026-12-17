"""Public entry point: resolve a EUR-Lex reference/URL/CELEX, fetch it,
parse it, write JSON."""

import json

from sources.eu.export import to_json
from sources.eu.fetch import FetchBlocked, FetchNotFound, fetch
from common.paths import CONVERSION_INDEX_PATH, OUTPUT_DIR
from sources.eu.resolve import UnresolvableReference, resolve

ONDEMAND_DIR = OUTPUT_DIR / "ondemand"


def _qa_status_for(celex):
    if not CONVERSION_INDEX_PATH.exists():
        return "unreviewed"
    index = json.loads(CONVERSION_INDEX_PATH.read_text(encoding="utf-8"))
    for group in ("base_regulations", "secondary_legislation"):
        for entry in index.get(group, []):
            if entry.get("celex") == celex and entry.get("qa_status") == "full":
                return "full"
    return "unreviewed"


def _error_result(error):
    return {"status": "error", "celex": None, "qa_status": None, "path": None, "error": str(error)}


def ingest(reference_or_url: str, force: bool = False) -> dict:
    """Resolve, fetch, parse, write output/ondemand/<celex>.json.

    An existing output is returned as-is unless `force`, which re-parses
    (from the cached source capture; fetch() only goes to the network when
    no capture exists) and overwrites it.
    """
    try:
        celex = resolve(reference_or_url)
    except UnresolvableReference as e:
        return _error_result(e)

    ONDEMAND_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ONDEMAND_DIR / f"{celex}.json"
    if out_path.exists() and not force:
        return {
            "status": "ok",
            "celex": celex,
            "qa_status": _qa_status_for(celex),
            "path": str(out_path),
            "error": None,
        }

    try:
        html_path, _pdf_path = fetch(celex)
    except FetchBlocked as e:
        return {"status": "blocked", "celex": celex, "qa_status": None, "path": None, "error": str(e)}
    except FetchNotFound as e:
        return {"status": "not_found", "celex": celex, "qa_status": None, "path": None, "error": str(e)}
    except Exception as e:
        return {
            "status": "error",
            "celex": celex,
            "qa_status": None,
            "path": None,
            "error": f"{type(e).__name__}: {e}",
        }

    try:
        data = to_json(html_path)
    except Exception as e:
        return {
            "status": "error",
            "celex": celex,
            "qa_status": None,
            "path": None,
            "error": f"{type(e).__name__}: {e}",
        }

    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "status": "ok",
        "celex": celex,
        "qa_status": _qa_status_for(celex),
        "path": str(out_path),
        "error": None,
    }
