"""Regenerate every UK output JSON after a parser change.

Deliberately unconditional — it always rewrites every file under source_documents/uk/, the same
contract as scripts/regen_eu_outputs.py. This exists because it didn't: for
most of this build, output/uk/*.json only refreshed if a human remembered to
re-run the CLI by hand after a parser fix. It didn't happen, the on-disk
JSON silently drifted from what the current parser actually produces, and a
review session spent real effort chasing a "discrepancy" that was purely
stale data — the exact class of problem that let output/secondary/ drift
unnoticed on the EU side for months. A stable diff across runs is the
reproducibility proof; skipping existing files would make "no change"
indistinguishable from "did not run".

Each document goes through the same invariant gate as scripts/ingest_uk_cli.py and is written only
if it passes; one failing document does not stop the run or replace its previous output.
`--only <slug>` regenerates one document, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.invariants import check_uk_document  # noqa: E402
from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from scripts._runner import gated_write, regen_main  # noqa: E402
from sources.uk.clml import load  # noqa: E402
from sources.uk.export import to_json  # noqa: E402


def sources(src_dir=None):
    """Every fetched UK document, SIs and Acts and `<slug>@<date>` versions alike."""
    return sorted((src_dir or SOURCE_DIR / "uk").glob("*.xml"))


def regenerate(src, out_dir):
    """Parse and gate one cached document; write it only if the gate passes. Returns an Outcome;
    mirrors sources.uk.ingest for a dated version."""
    slug = src.stem
    data = to_json(src)
    if "@" in slug:
        requested = slug.split("@", 1)[1]
        if not data["document"]["source_url"].endswith("/" + requested):
            raise RuntimeError(
                f"{src.name}: asked for the {requested} version but the source "
                f"identifies itself as {data['document']['source_url']!r}"
            )
        data["document"]["requested_date"] = requested
    return gated_write(out_dir / f"{slug}.json", data, check_uk_document(load(src), data))


def main(argv=None):
    out_dir = OUTPUT_DIR / "uk"
    return regen_main("regen_uk_outputs.py", __doc__, {src.stem: src for src in sources()},
                      lambda _slug, src: regenerate(src, out_dir), argv)


if __name__ == "__main__":
    sys.exit(main())
