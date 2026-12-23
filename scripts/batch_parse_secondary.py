"""Batch-parse every source_documents/secondary/*.html into output/secondary/<celex>.json.

Deterministic, no manual intervention. Also caches each act's PDF text beside it
(source_documents/secondary/<celex>.txt). One failing act does not stop the run; the exit status
is non-zero if any failed, and an act whose parse fails the source check is written under `_failed/`, not served. `--only <celex>` parses one act, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from common.pdf_text import get_pdf_text  # noqa: E402
from scripts._runner import gate_outcome, regen_main  # noqa: E402
from sources.eu.ingest import write_checked  # noqa: E402

RAW_DIR = SOURCE_DIR / "secondary"
OUT_DIR = OUTPUT_DIR / "secondary"


def parse_one(celex, html_path):
    path, _data, problems = write_checked(html_path, OUT_DIR, celex)
    get_pdf_text(html_path.with_suffix(".pdf"))  # writes source_documents/secondary/<celex>.txt, cached
    return gate_outcome(path, problems)


def main(argv=None):
    return regen_main("batch_parse_secondary.py", __doc__,
                      {p.stem: p for p in sorted(RAW_DIR.glob("*.html"))}, parse_one, argv)


if __name__ == "__main__":
    sys.exit(main())
