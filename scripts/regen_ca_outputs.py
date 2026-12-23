"""Regenerate every Canadian output JSON from the cached XML after a parser change.

Unconditional, like scripts/regen_uk_outputs.py: every cached `source_documents/ca/<stem>.xml`
is re-parsed and gated, and written by the ingest path (a failing document goes to output/ca/_failed/, keeps its
previous output and the exit status is non-zero). Source XML is not re-fetched; run
scripts/ingest_ca_cli.py for that. `--only <stem>` regenerates one document, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._runner import regen_main, result_outcome  # noqa: E402
from sources.ca.fetch import CA_SOURCE_DIR  # noqa: E402
from sources.ca.ingest import write_document  # noqa: E402
from sources.ca.resolve import document_id_for_stem  # noqa: E402


def regenerate(stem, src):
    return result_outcome(write_document(src, document_id_for_stem(stem)))  # the ingest path: gate, then write


def main(argv=None):
    return regen_main("regen_ca_outputs.py", __doc__,
                      {xml.stem: xml for xml in sorted(CA_SOURCE_DIR.glob("*.xml"))}, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
