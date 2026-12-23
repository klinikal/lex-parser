"""Public entry point: resolve an EBA reference, fetch, parse, check, write.

The flow and its failure policy are shared: see common/guidance_ingest.py.
"""

from pathlib import Path

from common import guidance_ingest
from common.guidance_ingest import remove_output as _remove  # noqa: F401  (scripts/ingest_guidance.py imports _remove)
from common.invariants import check_guidance_document
from common.paths import OUTPUT_DIR
from sources.eba import fetch as fetch_module
from sources.eba.documents import UnresolvableReference, resolve
from sources.eba.export import build

EBA_OUTPUT_DIR = OUTPUT_DIR / "guidance" / "eba"


def write_output(doc, pdf_path, out_dir: Path, retrieved_at=None, built=None) -> dict:
    """Parse a cached PDF (or use `built`, its `(data, body)`), run the gate, write the JSON. No network. Never raises."""
    return guidance_ingest.write_output(
        doc, pdf_path, out_dir, retrieved_at, build=build, check=check_guidance_document, layout=doc.layout, built=built
    )


def ingest(reference: str, force: bool = False) -> dict:
    """Resolve, fetch, parse, gate, write; any outcome other than "ok" removes the previous output."""
    return guidance_ingest.ingest(
        reference, force, resolve=resolve, unresolvable=UnresolvableReference, fetch_module=fetch_module,
        write_output=write_output, out_dir=EBA_OUTPUT_DIR
    )
