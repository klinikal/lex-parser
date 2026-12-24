"""Public entry point: resolve a EUR-Lex reference/URL/CELEX, fetch it,
parse it, check it against the source (`invariants.py`), write JSON. A parse that fails the check is
written under `_failed/` and not served (status `gate_failed`)."""

import json
import logging

from pathlib import Path

from common.atomic import kept_existing, write_gated_json
from sources.eu.export import to_json
from sources.eu.invariants import eu_source_check
from sources.eu.fetch import FetchBlocked, FetchNotFound, fetch
from common.paths import CONVERSION_INDEX_PATH, OUTPUT_DIR
from sources.eu.resolve import UnresolvableReference, resolve

ONDEMAND_DIR = OUTPUT_DIR / "ondemand"
log = logging.getLogger(__name__)


def _qa_status_for(celex):
    if not CONVERSION_INDEX_PATH.exists():
        return "unreviewed"
    index = json.loads(CONVERSION_INDEX_PATH.read_text(encoding="utf-8"))
    for group in ("base_regulations", "secondary_legislation"):
        for entry in index.get(group, []):
            if entry.get("celex") == celex and entry.get("qa_status") == "full":
                return "full"
    return "unreviewed"


def parse_checked(html_path):
    """Parse a cached capture and check it against its own source: (data, problems). The check's report (words
    compared, declared exclusions with their word counts) is written into the document as `source_check`."""
    data = to_json(html_path)
    problems, report = eu_source_check(Path(html_path).read_text(encoding="utf-8"), data)
    data["source_check"] = report
    return data, problems


def write_checked(html_path, out_dir, slug):
    """Gate first, then write: a passing parse becomes `<out_dir>/<slug>.json`, a failing one
    `<out_dir>/_failed/<slug>.json` and the served file is left as it was. Returns (path, data, problems)."""
    data, problems = parse_checked(html_path)
    return write_gated_json(out_dir, slug, data, problems), data, problems


def held_copy_of(celex, root):
    """(directory, id) of an output under `root` (or `root/secondary`, which the adapter also reads) that records
    this CELEX under any name, or None. Two such files are not guessed between: the first in name order wins and
    the adapter flags both."""
    for directory in (Path(root), Path(root) / "secondary"):
        for path in sorted(directory.glob("*.json")):
            try:
                recorded = json.loads(path.read_text(encoding="utf-8")).get("celex")
            except (OSError, ValueError, AttributeError):
                continue
            if recorded == celex:
                return directory, path.stem
    return None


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

    # An act already held outside ondemand/ (a friendly slug, or a secondary copy) is refreshed there: a second
    # copy in ondemand/ would be indexed twice.
    out_dir, document_id = held_copy_of(celex, ONDEMAND_DIR.parent) or (ONDEMAND_DIR, celex)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{document_id}.json"
    if out_path.exists() and not force:
        return {
            "status": "ok",
            "celex": celex,
            "document_id": document_id,
            "qa_status": _qa_status_for(celex),
            "path": str(out_path),
            "error": None,
        }

    try:
        html_path, _pdf_path = fetch(celex)
    except FetchBlocked as e:
        return {"status": "blocked", "celex": celex, "document_id": document_id,
                "qa_status": None, "path": None, "error": str(e)}
    except FetchNotFound as e:
        return {"status": "not_found", "celex": celex, "document_id": document_id,
                "qa_status": None, "path": None, "error": str(e)}
    except Exception as e:
        log.exception("eu ingest: fetching %s failed", celex)
        return {
            "status": "error",
            "celex": celex,
            "document_id": document_id,
            "qa_status": None,
            "path": None,
            "error": f"{type(e).__name__}: {e}",
        }

    try:
        path, _data, problems = write_checked(html_path, out_dir, document_id)
    except Exception as e:
        log.exception("eu ingest: parsing %s failed", celex)
        return {
            "status": "error",
            "celex": celex,
            "document_id": document_id,
            "qa_status": None,
            "path": None,
            "error": f"{type(e).__name__}: {e}",
        }

    if problems:
        return {
            "status": "gate_failed",
            "celex": celex,
            "document_id": document_id,
            "qa_status": None,
            "path": str(path),
            "error": "; ".join(problems[:10]) + (f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""),
            **kept_existing(out_dir, document_id),
        }
    return {
        "status": "ok",
        "celex": celex,
        "document_id": document_id,
        "qa_status": _qa_status_for(celex),
        "path": str(out_path),
        "error": None,
    }
