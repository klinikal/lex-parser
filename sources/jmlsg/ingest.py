"""Public entry point: resolve a JMLSG reference, fetch, parse, check, write.

Returns a status dict rather than raising (the caller is usually an agent
that has to report a failure). Unlike sources.uk.ingest, NOTHING is written
unless check_guidance_document finds no problems: a guideline that fails its
gate must not appear in output/ where the gateway would serve it.
"""

import json
from pathlib import Path

from common.atomic import write_text_atomic
from common.invariants import check_guidance_document
from common.paths import OUTPUT_DIR
from sources.jmlsg import fetch as fetch_module
from sources.jmlsg.documents import UnresolvableReference, resolve
from sources.jmlsg.export import build

JMLSG_OUTPUT_DIR = OUTPUT_DIR / "guidance" / "jmlsg"


def dumps(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _result(status, doc_id=None, path=None, error=None):
    # error is always a string (or None): the CLI json.dumps this, and an
    # exception object in it would raise instead of reporting.
    return {"status": status, "id": doc_id, "path": str(path) if path else None,
            "error": None if error is None else str(error)}


def _remove(target: Path) -> str:
    """Delete the served output; return a note if even that failed."""
    try:
        target.unlink(missing_ok=True)
        return ""
    except OSError as error:
        return f" (and the previous output could NOT be removed: {type(error).__name__}: {error})"


def write_output(doc, pdf_path, out_dir: Path, retrieved_at=None) -> dict:
    """Parse a cached PDF, run the gate, write the JSON. No network. Never raises.

    On ANY failure, including an unexpected exception at any stage, the
    existing output for this document is removed: a failed re-ingest must not
    leave the previous file behind to be served as if it were the current parse.
    """
    target = out_dir / f"{doc.slug}.json"

    def fail(status, error):
        return _result(status, doc.slug, error=f"{error}{_remove(target)}")

    try:
        data, body = build(pdf_path, doc, retrieved_at)
        problems = check_guidance_document(body, data, doc.scheme, None, doc.numbered_paragraphs)
        if problems:
            return fail("incomplete", "; ".join(problems))
        out_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, dumps(data))
    except Exception as error:
        return fail("error", f"{type(error).__name__}: {error}")
    return _result("ok", doc.slug, target)


def ingest(reference: str, force: bool = False) -> dict:
    """Failure policy: once the reference resolves, ANY outcome other than
    "ok" (a fetch failure, an unreadable file or sidecar, a failed gate, a
    wrong paragraph count, or any exception at all) removes the document's
    previous output, and the result is always a JSON-safe dict. The whole
    pipeline sits inside one try. The cached PDF is left alone: it is the
    source, and a failed re-fetch never replaces it."""
    try:
        doc = resolve(reference)
    except UnresolvableReference as error:
        return _result("error", error=error)
    if doc.layout is None:
        return _result("unsupported", doc.slug, error="sources.jmlsg has no layout for this document yet; nothing was written")
    target = JMLSG_OUTPUT_DIR / f"{doc.slug}.json"

    def failed(status, error):
        return _result(status, doc.slug, error=f"{error}{_remove(target)}")

    try:
        pdf = fetch_module.fetch(doc, force=force)
        meta = fetch_module.read_meta(doc)
        return write_output(doc, pdf, JMLSG_OUTPUT_DIR, meta.get("retrieved_at"))
    except fetch_module.FetchNotFound as error:
        return failed("not_found", error)
    except fetch_module.FetchFailed as error:
        return failed("fetch_failed", error)
    except Exception as error:
        return failed("error", f"{type(error).__name__}: {error}")
