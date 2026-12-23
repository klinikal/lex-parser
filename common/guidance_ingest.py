"""Resolve a guidance reference, fetch, parse, check, write: the flow every guidance publisher shares.

Returns a status dict rather than raising (the caller is usually an agent that has to report a failure).
Unlike sources.uk.ingest, NOTHING is written unless check_guidance_document finds no problems: a guideline
that fails its gate must not appear in output/ where the gateway would serve it.

Each publisher's `ingest.py` is a thin module that passes in its own resolve, fetch module, build, gate and
output directory at call time (tests patch those on the publisher's module).

Failure policy: once the reference resolves, ANY outcome other than "ok" (a fetch failure, an unreadable file
or sidecar, a failed gate, a wrong paragraph count, or any exception at all) removes the document's previous
output, and the result is always a JSON-safe dict. The cached PDF is left alone: it is the source, and a
failed re-fetch never replaces it. (This differs from write_gated_json, which keeps the old file.)
"""

import json
from pathlib import Path

from common.atomic import write_text_atomic


def dumps(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def result(status, doc_id=None, path=None, error=None):
    # error is always a string (or None): the CLI json.dumps this, and an
    # exception object in it would raise instead of reporting.
    return {"status": status, "id": doc_id, "path": str(path) if path else None,
            "error": None if error is None else str(error)}


def remove_output(target: Path) -> str:
    """Delete the served output; return a note if even that failed."""
    try:
        target.unlink(missing_ok=True)
        return ""
    except OSError as error:
        return f" (and the previous output could NOT be removed: {type(error).__name__}: {error})"


def write_output(doc, pdf_path, out_dir: Path, retrieved_at, *, build, check, layout, built=None) -> dict:
    """Parse a cached PDF, run the gate, write the JSON. No network. Never raises.

    On ANY failure, including an unexpected exception at any stage, the
    existing output for this document is removed: a failed re-ingest must not
    leave the previous file behind to be served as if it were the current parse.
    `check` is check_guidance_document; `layout` is the layout the gate is given (None for JMLSG).
    `built`, if given, is the `(data, body)` pair `build` already returned for this document: the parse is
    not repeated, but the gate still runs on it immediately before the write.
    """
    target = out_dir / f"{doc.slug}.json"

    def fail(status, error):
        return result(status, doc.slug, error=f"{error}{remove_output(target)}")

    try:
        data, body = built if built is not None else build(pdf_path, doc, retrieved_at)
        problems = check(body, data, doc.scheme, layout, doc.numbered_paragraphs)
        if problems:
            return fail("incomplete", "; ".join(problems))
        out_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, dumps(data))
    except Exception as error:
        return fail("error", f"{type(error).__name__}: {error}")
    return result("ok", doc.slug, target)


def ingest(reference: str, force: bool, *, resolve, unresolvable, fetch_module, write_output, out_dir: Path,
           unsupported=None) -> dict:
    """`unsupported(doc)`, if given, returns a message when the document cannot be ingested yet (nothing is
    written or removed), else None."""
    try:
        doc = resolve(reference)
    except unresolvable as error:
        return result("error", error=error)
    if unsupported is not None and (message := unsupported(doc)):
        return result("unsupported", doc.slug, error=message)
    target = out_dir / f"{doc.slug}.json"

    def failed(status, error):
        return result(status, doc.slug, error=f"{error}{remove_output(target)}")

    try:
        pdf = fetch_module.fetch(doc, force=force)
        meta = fetch_module.read_meta(doc)
        return write_output(doc, pdf, out_dir, meta.get("retrieved_at"))
    except fetch_module.FetchNotFound as error:
        return failed("not_found", error)
    except fetch_module.FetchFailed as error:
        return failed("fetch_failed", error)
    except Exception as error:
        return failed("error", f"{type(error).__name__}: {error}")
