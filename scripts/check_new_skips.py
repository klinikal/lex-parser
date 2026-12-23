#!/usr/bin/env python3
"""Fail if a run skips a test that is not in the committed skip baseline (rule 12).

A default-tier test runs with no fetched data. CI has no `output/` and no `source_documents/`, so a test
that needs them skips instead of failing, and a new one goes unnoticed. `tests/skip_baseline.txt` lists
the test ids that skip in a no-data run today (tests on licensed documents that cannot be committed).
This check fails when a run skips an id that is not listed (a new test that needs fetched data: give it a
committed fixture or a `tmp_path` document, or move it to the `documents` or `slow` tier), and when the
baseline lists an id that no longer skips (it now runs or was deleted: remove the line, so the baseline
only ever shrinks).

Usage (CI runs the first form; the junit file comes from `pytest --junitxml`):

    python scripts/check_new_skips.py --junit junit.xml
    python scripts/check_new_skips.py --junit junit.xml --update    # rewrite the baseline, in a no-data checkout

The old skip-count ceiling in `scripts/check_skip_budget.py` is gone (this check replaces it); that script still checks
failures and the pass floor.
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "tests" / "skip_baseline.txt"
RULE = "Rule 12 (docs/engineering-rules.md)"


def skipped_ids(junit_xml: str) -> set[str]:
    """Ids (`classname::name`) of every test case that skipped in a pytest junit report."""
    ids = set()
    for case in ET.fromstring(junit_xml).iter("testcase"):
        if case.find("skipped") is not None:
            ids.add(f"{case.get('classname', '')}::{case.get('name', '')}")
    return ids


def read_baseline(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")}


def populated_data_dirs(root: Path) -> list[str]:
    """`output/` and `source_documents/` under root that hold anything: a run there skips far fewer tests than CI."""
    return [d for d in ("output", "source_documents") if (root / d).is_dir() and any((root / d).iterdir())]


def compare(skipped: set[str], baseline: set[str]) -> list[str]:
    """Problems: ids that skip but are not in the baseline, and baseline ids that no longer skip."""
    problems = []
    new, stale = sorted(skipped - baseline), sorted(baseline - skipped)
    if new:
        problems.append(
            f"{RULE}: {len(new)} test(s) skip in a run with no fetched data and are not in tests/skip_baseline.txt. "
            "A default-tier test must run without fetched data: give it a committed fixture or build a small "
            "document in tmp_path, or move it to the `documents` or `slow` tier. New ids:\n  " + "\n  ".join(new)
        )
    if stale:
        problems.append(
            f"{RULE}: {len(stale)} id(s) in tests/skip_baseline.txt no longer skip (they run, were re-tiered or "
            "were removed). Regenerate the baseline in this change. Stale ids:\n  " + "\n  ".join(stale)
        )
    if new or stale:
        problems.append(REGENERATE)
    return problems


REGENERATE = (
    "To regenerate: in a checkout with NO output/ or source_documents/, run "
    "`python -m pytest tests/ sources/ common/ -n auto --dist loadfile -q --junitxml=junit.xml` then "
    "`python scripts/check_new_skips.py --junit junit.xml --update`, and commit tests/skip_baseline.txt. "
    "Only do this for removed or re-tiered tests, never to admit a new skip."
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--junit", required=True, help="pytest --junitxml output of a no-data run")
    parser.add_argument("--baseline", default=str(BASELINE))
    parser.add_argument("--root", default=str(ROOT), help="checkout whose output/ and source_documents/ must be empty")
    parser.add_argument("--update", action="store_true", help="rewrite the baseline from this run")
    args = parser.parse_args(argv)
    populated = populated_data_dirs(Path(args.root))
    if populated:
        print(
            f"check_new_skips: {', '.join(populated)} hold data here, so this run skips fewer tests than CI and "
            f"would misreport the baseline. Run it in a checkout without them (git worktree add --detach <dir> HEAD). "
            + REGENERATE,
            file=sys.stderr,
        )
        return 2
    try:
        skipped = skipped_ids(Path(args.junit).read_text(encoding="utf-8"))
    except (OSError, ET.ParseError) as error:
        print(f"check_new_skips: cannot read {args.junit}: {error}", file=sys.stderr)
        return 2
    baseline_path = Path(args.baseline)
    if args.update:
        header = "# Tests that skip in a no-data run. Regenerate: scripts/check_new_skips.py --junit <file> --update\n"
        baseline_path.write_text(header + "".join(f"{i}\n" for i in sorted(skipped)), encoding="utf-8")
        print(f"check_new_skips: wrote {len(skipped)} ids to {baseline_path}")
        return 0
    problems = compare(skipped, read_baseline(baseline_path.read_text(encoding="utf-8")))
    for problem in problems:
        print(problem)
    print(f"check_new_skips: {len(skipped)} skipped, {'baseline differs' if problems else 'matches baseline'}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
