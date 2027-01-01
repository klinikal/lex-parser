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

Each document goes through the same invariant gate as scripts/ingest_uk_cli.py and goes where the gate says (output/uk/, or output/uk/_failed/); one failing document does not stop the run or replace its previous output.
`--only <slug>` regenerates one document, `--dry-run` lists them.
"""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.uk.invariants import check_uk_document  # noqa: E402
from common.paths import OUTPUT_DIR, SOURCE_DIR  # noqa: E402
from common.atomic import write_gated_json  # noqa: E402
from scripts._runner import gate_outcome, regen_main  # noqa: E402
from sources.uk.clml import load  # noqa: E402
from sources.uk.export import to_json  # noqa: E402


def sources(src_dir=None):
    """Every fetched UK document, SIs and Acts and `<slug>@<date>` versions alike."""
    return sorted((src_dir or SOURCE_DIR / "uk").glob("*.xml"))


def regenerate(src, out_dir):
    """Parse and gate one cached document; write it only if the gate passes. Returns an Outcome;
    mirrors sources.uk.ingest for a dated version."""
    slug = src.stem
    # as_at is the day of this regeneration, not the XML's fetch date; a dated version uses its own date instead
    # (the output says which, in `as_at_basis`)
    data = to_json(src, as_at=datetime.date.today().isoformat())
    if "@" in slug:
        requested = slug.split("@", 1)[1]
        if not data["document"]["source_url"].endswith("/" + requested):
            raise RuntimeError(
                f"{src.name}: asked for the {requested} version but the source "
                f"identifies itself as {data['document']['source_url']!r}"
            )
        data["document"]["requested_date"] = requested
    # sources.uk.ingest has no gate-first writer to call (its gate and write sit inline in ingest()), so this
    # repeats its two calls: the same gate, the same write_gated_json.
    problems = check_uk_document(load(src), data)
    return gate_outcome(write_gated_json(out_dir, slug, data, problems), problems)


def main(argv=None):
    out_dir = OUTPUT_DIR / "uk"
    return regen_main("regen_uk_outputs.py", __doc__, {src.stem: src for src in sources()},
                      lambda _slug, src: regenerate(src, out_dir), argv)


if __name__ == "__main__":
    sys.exit(main())
