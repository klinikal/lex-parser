"""Regenerate every FCA guidance output JSON from its cached source PDF.

Unconditional, like scripts/regen_guidance_outputs.py (EBA): always rewrites
every file it can, so an unchanged diff is the reproducibility proof. No
network: a document whose PDF is not in source_documents/fca_guidance/ is
skipped and said so (fetch it with sources.fca_guidance.scripts.ingest).

    .venv/bin/python -m sources.fca_guidance.scripts.regen
"""

import sys
from pathlib import Path

from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.fca_guidance import fetch as fca_fetch
from sources.fca_guidance.documents import DOCUMENTS
from sources.fca_guidance.ingest import write_output


def regen(source_dir: Path = SOURCE_DIR, output_dir: Path = OUTPUT_DIR) -> tuple[int, int]:
    written = failed = 0
    for doc in DOCUMENTS.values():
        pdf = fca_fetch.pdf_path(doc, source_dir / "fca_guidance")
        if not pdf.exists():
            print(f"skip {doc.slug}: {pdf} not fetched")
            continue
        meta = fca_fetch.read_meta(doc, source_dir / "fca_guidance")
        result = write_output(doc, pdf, output_dir / "guidance" / "fca", meta.get("retrieved_at"))
        if result["status"] == "ok":
            print(f"wrote {result['path']}")
            written += 1
        else:
            print(f"FAILED {doc.slug}: {result['status']}: {result['error']}")
            failed += 1
    print(f"\n{written} files regenerated, {failed} failed")
    if written == 0 and not failed:
        print("NOTHING REGENERATED: no source PDF is present, so this run proved nothing.", file=sys.stderr)
    return written, failed


if __name__ == "__main__":
    w, f = regen()
    raise SystemExit(1 if f or not w else 0)
