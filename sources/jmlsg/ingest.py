"""Public entry point: resolve a JMLSG reference, fetch, parse, check, write.

The flow and its failure policy are shared: see common/guidance_ingest.py.
JMLSG's gate is given no layout, and a document with none is reported "unsupported".
"""

from pathlib import Path

from common import guidance_ingest
from common.invariants import check_guidance_document
from common.paths import OUTPUT_DIR
from sources.jmlsg import fetch as fetch_module
from sources.jmlsg.documents import UnresolvableReference, resolve
from sources.jmlsg.export import build

JMLSG_OUTPUT_DIR = OUTPUT_DIR / "guidance" / "jmlsg"


def _unsupported(doc):
    if doc.layout is None:
        return "sources.jmlsg has no layout for this document yet; nothing was written"


def write_output(doc, pdf_path, out_dir: Path, retrieved_at=None, built=None) -> dict:
    """Parse a cached PDF (or use `built`, its `(data, body)`), run the gate, write the JSON. No network. Never raises."""
    return guidance_ingest.write_output(
        doc, pdf_path, out_dir, retrieved_at, build=build, check=check_guidance_document, layout=None, built=built
    )


def ingest(reference: str, force: bool = False) -> dict:
    """Resolve, fetch, parse, gate, write; any outcome other than "ok" keeps the previously served file."""
    return guidance_ingest.ingest(
        reference, force, resolve=resolve, unresolvable=UnresolvableReference, fetch_module=fetch_module,
        write_output=write_output, out_dir=JMLSG_OUTPUT_DIR,
        unsupported=_unsupported
    )
