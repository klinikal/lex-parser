"""Regenerate every Canadian output JSON from the cached XML after a parser change.

Unconditional, like scripts/regen_uk_outputs.py: it rewrites every document
below and reports invariant problems, so stale output cannot be mistaken for
a current parse. Source XML is not re-fetched; run scripts/ingest_ca_cli.py
for that.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.ca.fetch import CA_SOURCE_DIR  # noqa: E402
from sources.ca.ingest import write_document  # noqa: E402
from sources.ca.resolve import document_id_for_stem  # noqa: E402

# Bank Act; Proceeds of Crime (Money Laundering) and Terrorist Financing Act and
# the PCMLTF regulations; Retail Payment Activities Act and its regulations.
SLUGS = [
    "B-1.01",
    "P-24.501", "SOR-2002-184", "SOR-2001-317", "SOR-2002-412", "SOR-2007-121", "SOR-2007-292",
    "R-7.36", "SOR-2023-229",
]


def main():
    failed = 0
    for slug in SLUGS:
        src = CA_SOURCE_DIR / f"{slug}.xml"
        if not src.exists():
            print(f"skip {slug}: {src} not fetched")
            continue
        result = write_document(src, document_id_for_stem(slug))
        print(f"{result['status']:10} {slug} -> {result['path']}" + (f"\n    {result['error']}" if result["error"] else ""))
        failed += result["status"] != "ok"
    return 1 if failed else 0


if __name__ == "__main__":
    from gateway import index

    status = main()
    index.refresh()  # the gateway's index follows the files just written
    sys.exit(status)
