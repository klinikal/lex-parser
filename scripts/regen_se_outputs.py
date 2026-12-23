"""Rewrite every Swedish output after a change to the mapper or common/schema.py.

Same contract as regen_eu_outputs.py / regen_uk_outputs.py: unconditional, no
skip-if-exists. A stable output across runs is itself the reproducibility
proof — CLAUDE.md records two occasions where outputs drifted from the parser
unnoticed and produced a wrong conclusion from stale data.

This is a thin wrapper over sources.se.scripts.convert so the scope lives in
ONE place (sources/se/scope.py). It then re-ingests anything already on disk
that the scope does not cover, so a document someone pulled in by hand is
refreshed rather than silently left stale beside freshly written neighbours.

Failures (a document the converter's gate finds unserved, or that fails to re-ingest) give a
non-zero exit. `--only <document id>` (e.g. `2015:1016`, `FFFS/2017:2`) re-ingests just those
documents from the mirror instead of converting the whole scope; `--dry-run` lists the scope.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR  # noqa: E402
from scripts._runner import OK, Outcome, Summary, finish, regen_main, regen_parser, parse_args  # noqa: E402
from sources.se.ingest import ingest  # noqa: E402
from sources.se.resolve import UnresolvableReference, resolve, slug  # noqa: E402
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


def _reingest(document_id, _item=None):
    result = ingest(document_id, force=True)
    return Outcome(result["status"], result["path"], result["error"])


def main(argv=None):
    args = parse_args(regen_parser("regen_se_outputs.py", __doc__), sys.argv[1:] if argv is None else argv)
    if isinstance(args, int):
        return args
    if args.only:  # a few documents: re-ingest each from the mirror rather than sweep the whole dump
        for wanted in args.only:
            try:
                resolve(wanted)
            except UnresolvableReference as error:
                print(f"regen_se_outputs.py: error: unknown document id: {error}", file=sys.stderr)
                return 2
        return regen_main("regen_se_outputs.py", __doc__, {i: None for i in args.only}, _reingest, argv)
    if args.dry_run:
        return 0 if convert(list_only=True) is not None else 2

    before = set(_on_disk())
    report = convert()
    if report is None:
        return 2
    summary = Summary()
    print(f"{report['agency']} agency regulations + {report['statutes']} statutes regenerated")
    summary.ok = len(report["converted"]) - len(report["unserved"])
    for document_id, problems in report["unserved"]:
        summary.add(document_id, Outcome("unserved", None,
                                         f"{len(problems)} source text node(s) missing from the gateway; first: {problems[0]}"))

    # Anything that was on disk before and this run did NOT rewrite, i.e. a
    # document ingested on demand from outside the declared scope.
    #
    # This must come from the converter's own report, never from listing
    # output/se/ again: convert() writes into that directory without clearing
    # it, so a post-run listing is a superset of what was just converted and
    # `before - listing` is always empty. Read off disk, this loop silently
    # never ran and out-of-scope documents stayed stale after a mapper change.
    for document_id in sorted(before - report["converted"]):
        outcome = _reingest(document_id)
        if outcome.status == OK:
            outcome = Outcome(OK, f"{OUTPUT_DIR / 'se' / (slug(document_id) + '.json')} (outside scope)")
        summary.add(document_id, outcome)

    for document_id, reason in report["refused"]:
        print(f"refused {document_id}: {reason}")
    for document_id in report["missing"]:
        print(f"not in mirror: {document_id}")
    return finish(summary)


if __name__ == "__main__":
    sys.exit(main())
