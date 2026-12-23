"""Regenerate every guidance output JSON from its cached source PDF.

Unconditional, like scripts/regen_uk_outputs.py: it always rewrites every
file it can, so an unchanged diff is the reproducibility proof and a stale
output cannot sit unnoticed after a parser change. No network: a document
whose PDF is not in source_documents/ is skipped and said so (fetch it with
scripts/ingest_guidance_cli.py). Takes no arguments besides `--help`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import guidance_tags
from scripts._runner import Summary, finish, parse_args, plain_parser
from common.paths import OUTPUT_DIR, SOURCE_DIR
from sources.eba import documents as eba_documents
from sources.eba import fetch as eba_fetch
from sources.eba import ingest as eba_ingest
from sources.esma import documents as esma_documents
from sources.esma import fetch as esma_fetch
from sources.esma import ingest as esma_ingest
from sources.fca_guidance import documents as fca_documents
from sources.fca_guidance import fetch as fca_fetch
from sources.fca_guidance import ingest as fca_ingest
from sources.jmlsg import documents as jmlsg_documents
from sources.jmlsg import fetch as jmlsg_fetch
from sources.jmlsg import ingest as jmlsg_ingest

# (output directory under output/guidance/, source directory under source_documents/, registry, fetch module, writer).
# FCA's PDFs live in source_documents/fca_guidance/ (sources/fca is the Handbook API client) but are served from output/guidance/fca/.
PUBLISHERS = (
    ("eba", "eba", eba_documents.DOCUMENTS, eba_fetch, eba_ingest.write_output),
    ("esma", "esma", esma_documents.DOCUMENTS, esma_fetch, esma_ingest.write_output),
    ("fca", "fca_guidance", fca_documents.DOCUMENTS, fca_fetch, fca_ingest.write_output),
    ("jmlsg", "jmlsg", jmlsg_documents.DOCUMENTS, jmlsg_fetch, jmlsg_ingest.write_output),
)


def regen(source_dir: Path = SOURCE_DIR, output_dir: Path = OUTPUT_DIR) -> tuple[int, int]:
    written = failed = 0
    guidance_tags.write_vocabulary(output_dir)  # the vocabulary document.tags is read against, exported with the outputs
    for issuer, source_name, documents, fetcher, write_output in PUBLISHERS:
        for doc in documents.values():
            if getattr(doc, "layout", True) is None:
                print(f"skip {doc.slug}: registered but no layout built yet")
                continue
            pdf = fetcher.pdf_path(doc, source_dir / source_name)
            if not pdf.exists():
                print(f"skip {doc.slug}: {pdf} not fetched")
                continue
            meta = fetcher.read_meta(doc, source_dir / source_name)
            result = write_output(doc, pdf, output_dir / "guidance" / issuer, meta.get("retrieved_at"))
            if result["status"] == "ok":
                print(f"wrote {result['path']}")
                written += 1
            else:
                print(f"FAILED {doc.slug}: {result['status']}: {result['error']}", file=sys.stderr)
                failed += 1
    return written, failed


def main(argv=None):
    args = parse_args(plain_parser("regen_guidance_outputs.py", __doc__), sys.argv[1:] if argv is None else argv)
    if isinstance(args, int):
        return args
    written, failed = regen()
    summary = Summary()
    summary.ok, summary.failed = written, ["see FAILED lines above"] * failed
    return finish(summary)  # the index refresh result is reported and decides the exit code


if __name__ == "__main__":
    sys.exit(main())
