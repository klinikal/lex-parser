"""Regenerate every Canadian output JSON from the cached XML after a parser change.

Unconditional, like scripts/regen_uk_outputs.py: every cached `source_documents/ca/<stem>.xml`
is re-parsed and gated, and written only if the gate passes (a failing document keeps its
previous output and the exit status is non-zero). Source XML is not re-fetched; run
scripts/ingest_ca_cli.py for that. `--only <stem>` regenerates one document, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.invariants import check_ca_document  # noqa: E402
from scripts._runner import gated_write, regen_main  # noqa: E402
from sources.ca.export import to_json  # noqa: E402
from sources.ca.fetch import CA_SOURCE_DIR  # noqa: E402
from sources.ca.ingest import CA_OUTPUT_DIR  # noqa: E402
from sources.ca.laws import load  # noqa: E402


def regenerate(stem, src):
    data = to_json(src)
    return gated_write(CA_OUTPUT_DIR / f"{stem}.json", data, check_ca_document(load(src), data))


def main(argv=None):
    return regen_main("regen_ca_outputs.py", __doc__,
                      {xml.stem: xml for xml in sorted(CA_SOURCE_DIR.glob("*.xml"))}, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
