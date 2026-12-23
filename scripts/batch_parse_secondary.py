"""Batch-parse every source_documents/secondary/*.html into output/secondary/<celex>.json.

Deterministic, no manual intervention. Also caches each act's PDF text beside it
(source_documents/secondary/<celex>.txt). One failing act does not stop the run; the exit status
is non-zero if any failed. `--only <celex>` parses one act, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from common.pdf_text import get_pdf_text  # noqa: E402
from common.atomic import write_json_atomic  # noqa: E402
from scripts._runner import OK, Outcome, regen_main  # noqa: E402
from sources.eu.export import to_json  # noqa: E402

RAW_DIR = SOURCE_DIR / "secondary"
OUT_DIR = OUTPUT_DIR / "secondary"


def parse_one(celex, html_path):
    data = to_json(html_path)
    get_pdf_text(html_path.with_suffix(".pdf"))  # writes source_documents/secondary/<celex>.txt, cached
    return Outcome(OK, str(write_json_atomic(OUT_DIR / f"{celex}.json", data)))  # EU has no invariant gate


def main(argv=None):
    return regen_main("batch_parse_secondary.py", __doc__,
                      {p.stem: p for p in sorted(RAW_DIR.glob("*.html"))}, parse_one, argv)


if __name__ == "__main__":
    sys.exit(main())
