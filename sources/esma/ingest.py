"""Public entry point: resolve an ESMA reference, fetch, parse, check, write.

Same failure policy as sources.eba.ingest: nothing is written unless
check_guidance_document finds no problems, any outcome other than "ok"
removes the document's previous output, and the result is always a
JSON-safe dict.
"""

from pathlib import Path

from common.atomic import write_text_atomic
from common.invariants import check_guidance_document
from common.paths import OUTPUT_DIR
from sources.eba.ingest import _remove, _result, dumps
from sources.esma import fetch as fetch_module
from sources.esma.documents import UnresolvableReference, resolve
from sources.esma.export import build

ESMA_OUTPUT_DIR = OUTPUT_DIR / "guidance" / "esma"


def write_output(doc, pdf_path, out_dir: Path, retrieved_at=None) -> dict:
    """Parse a cached PDF, run the gate, write the JSON. No network. Never raises."""
    target = out_dir / f"{doc.slug}.json"

    def fail(status, error):
        return _result(status, doc.slug, error=f"{error}{_remove(target)}")

    try:
        data, body = build(pdf_path, doc, retrieved_at)
        problems = check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs)
        if problems:
            return fail("incomplete", "; ".join(problems))
        out_dir.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, dumps(data))
    except Exception as error:
        return fail("error", f"{type(error).__name__}: {error}")
    return _result("ok", doc.slug, target)


def ingest(reference: str, force: bool = False) -> dict:
    try:
        doc = resolve(reference)
    except UnresolvableReference as error:
        return _result("error", error=error)
    target = ESMA_OUTPUT_DIR / f"{doc.slug}.json"

    def failed(status, error):
        return _result(status, doc.slug, error=f"{error}{_remove(target)}")

    try:
        pdf = fetch_module.fetch(doc, force=force)
        meta = fetch_module.read_meta(doc)
        return write_output(doc, pdf, ESMA_OUTPUT_DIR, meta.get("retrieved_at"))
    except fetch_module.FetchNotFound as error:
        return failed("not_found", error)
    except fetch_module.FetchFailed as error:
        return failed("fetch_failed", error)
    except Exception as error:
        return failed("error", f"{type(error).__name__}: {error}")
