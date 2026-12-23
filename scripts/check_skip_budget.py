#!/usr/bin/env python3
"""Fail if the test suite skips more tests than a declared budget.

Why this exists: `source_documents/` and `output/` are gitignored, so a
fresh clone has neither. Tests that need fetched data skip instead of
failing, which is correct behaviour — but a skip count that silently grows
is how a real regression (a test that should now run against a committed
fixture but doesn't) goes unnoticed. This script pins the number.

SKIP_BUDGET is the most skips a fresh clone may report; MIN_PASSED is the fewest passes
it may report, so a run that quietly collects far fewer tests (a deselected directory,
a wrong marker) fails instead of going green. Both are measured on a fresh clone with
network tests deselected (pytest.ini addopts). Change either only after re-measuring,
and never to make a red run green; lower MIN_PASSED when tests are removed on purpose.
History of the budget is in `git log -p scripts/check_skip_budget.py`.

Local use (the same check CI runs), either of:

    .venv/bin/python scripts/check_skip_budget.py                 # runs the suite itself
    .venv/bin/python -m pytest tests/ sources/ common/ -n auto --dist loadfile -q -rfE | tee out.txt
    .venv/bin/python scripts/check_skip_budget.py --from out.txt  # reads a saved run

Exit codes: 0 = within budget, 1 = over budget, under the floor, or the suite reported
failures/errors, 2 = no pytest summary line found (usage/collection error, or a
truncated or empty file).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A fresh clone skips the tests gated on gitignored data (source_documents/, output/)
# and on licensed PDFs that cannot be committed; they run for anyone who has that data.
SKIP_BUDGET = 598
# ~3.2k tests pass in a fresh clone (3812 collected, minus skips); the floor leaves headroom.
MIN_PASSED = 3000

_COUNT_RE = re.compile(r"(\d+) (passed|failed|skipped|deselected|error|errors)")
_SUMMARY_RE = re.compile(r"^=*\s*(?:\d+ \w+(?:, )?)+.* in [\d.]+s")


def parse_summary(pytest_output: str) -> dict[str, int] | None:
    """Extract counts from pytest's final summary line.

    Returns a dict like {"passed": 383, "skipped": 160, ...} with any
    category absent from the summary defaulting to 0, or None if no
    recognizable summary line is present at all (collection/usage error).
    """
    last_line = None
    for line in pytest_output.splitlines():
        if _COUNT_RE.search(line) and _SUMMARY_RE.match(line.strip()):
            last_line = line
    if last_line is None:
        return None
    counts = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0}
    for number, label in _COUNT_RE.findall(last_line):
        key = "error" if label.startswith("error") else label
        counts[key] = int(number)
    return counts


def check_budget(counts: dict[str, int], budget: int, min_passed: int = 0) -> tuple[bool, str]:
    """Return (ok, message) for a parsed counts dict against `budget` and the `min_passed` floor."""
    if counts["failed"] or counts["error"]:
        return False, (
            f"suite reported failures/errors (failed={counts['failed']}, "
            f"error={counts['error']}) — not a skip-budget concern, but a red flag"
        )
    skipped = counts["skipped"]
    if skipped > budget:
        return False, f"skipped={skipped} exceeds budget={budget}"
    if counts["passed"] < min_passed:
        return False, f"passed={counts['passed']} is under the floor of {min_passed}: tests are being lost, not skipped"
    return True, f"skipped={skipped} within budget={budget}, passed={counts['passed']} at or above floor={min_passed}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # `--from FILE` reads the summary from a pytest run already saved to FILE
    # (CI runs the suite once and pipes it here) instead of re-running it.
    if len(argv) == 2 and argv[0] == "--from":
        try:
            output = Path(argv[1]).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"check_skip_budget: cannot read {argv[1]}: {exc}", file=sys.stderr)
            return 2
    else:
        output = _run_suite()

    counts = parse_summary(output)
    if counts is None:
        print("check_skip_budget: could not parse a pytest summary line", file=sys.stderr)
        return 2

    ok, message = check_budget(counts, SKIP_BUDGET, MIN_PASSED)
    print(f"check_skip_budget: {message}")
    return 0 if ok else 1


def _run_suite() -> str:
    # --ignore excludes this script's own test file: it shells out to this
    # same script (see tests/test_skip_budget.py), so including it here
    # would recursively refork the whole suite.
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest", "tests/", "sources/", "common/", "-q",
            "--ignore=tests/test_skip_budget.py",
            # Match CI's scheduling so expensive module-scoped fixtures are built once.
            "-n", "auto", "--dist", "loadfile",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    print(output)
    return output


if __name__ == "__main__":
    raise SystemExit(main())
