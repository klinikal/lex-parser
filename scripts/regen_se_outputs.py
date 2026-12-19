"""Rewrite every Swedish output after a change to the mapper or common/schema.py.

Same contract as regen_eu_outputs.py / regen_uk_outputs.py: unconditional, no
skip-if-exists. A stable output across runs is itself the reproducibility
proof — CLAUDE.md records two occasions where outputs drifted from the parser
unnoticed and produced a wrong conclusion from stale data.

This is a thin wrapper over sources.se.scripts.convert so the scope lives in
ONE place (sources/se/scope.py). It then re-ingests anything already on disk
that the scope does not cover, so a document someone pulled in by hand is
refreshed rather than silently left stale beside freshly written neighbours.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR  # noqa: E402
from sources.se.ingest import ingest  # noqa: E402
from sources.se.resolve import slug  # noqa: E402
from sources.se.scripts.convert import convert  # noqa: E402


def _on_disk():
    se_dir = OUTPUT_DIR / "se"
    if not se_dir.exists():
        return []
    ids = []
    for path in sorted(se_dir.glob("*.json")):
        series, year, number = path.stem.split("-", 2)
        ids.append(f"{year}:{number}" if series == "sfs" else f"{series}/{year}:{number}")
    return ids


def main():
    before = set(_on_disk())
    report = convert()
    if report is None:
        return 2
    print(f"{report['agency']} agency regulations + {report['statutes']} statutes regenerated")

    # Anything that was on disk before and this run did NOT rewrite, i.e. a
    # document ingested on demand from outside the declared scope.
    #
    # This must come from the converter's own report, never from listing
    # output/se/ again: convert() writes into that directory without clearing
    # it, so a post-run listing is a superset of what was just converted and
    # `before - listing` is always empty. Read off disk, this loop silently
    # never ran and out-of-scope documents stayed stale after a mapper change.
    leftovers = sorted(before - report["converted"])
    failures = 0
    for document_id in leftovers:
        status = ingest(document_id, force=True)
        if status["status"] == "ok":
            print(f"wrote {OUTPUT_DIR / 'se' / (slug(document_id) + '.json')} (outside scope)")
        else:
            failures += 1
            print(f"FAILED {document_id}: {status['status']} — {status['error']}", file=sys.stderr)

    for document_id, reason in report["refused"]:
        print(f"refused {document_id}: {reason}")
    for document_id in report["missing"]:
        print(f"not in mirror: {document_id}")
    return 1 if failures else 0


if __name__ == "__main__":
    from gateway import index

    status = main()
    index.refresh()  # the gateway's index follows the files just written
    sys.exit(status)
