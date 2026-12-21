#!/usr/bin/env python3
"""Fail if the test suite skips more tests than a declared budget.

Why this exists: `source_documents/` and `output/` are gitignored, so a
fresh clone has neither. Tests that need fetched data skip instead of
failing, which is correct behaviour — but a skip count that silently grows
is how a real regression (a test that should now run against a committed
fixture but doesn't) goes unnoticed. This script pins the number.

The budget below was measured on this branch (feat/ws6-ci, based on
feat/v3-integration, after WS1's EU fixtures and WS2's UK fixtures landed)
with network tests deselected via pytest.ini's `addopts`. Re-measure with:

    .venv/bin/python -m pytest tests/ sources/ common/ -q

In CI the suite runs once and its output is passed in with
`--from FILE`, so the suite is not run a second time.

Exit codes: 0 = skip count is at or under budget, 1 = over budget or the
suite itself reported failures/errors, 2 = could not parse a pytest
summary line at all (usage/collection error).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Measured 2026-09-18: 393 passed, 167 skipped, 3 deselected, 0 failed,
# 0 errors, running with --ignore=tests/test_skip_budget.py (this script's
# own test shells out to this script, so including it would re-fork the
# suite recursively). A full run including that file reports 8 more passes.
#
# The 167 skips are almost all whole-document tests parametrised over the
# gitignored source_documents/ tree: absent in a fresh clone, present
# locally. They are deliberate dual coverage, not dead weight - the fixture
# oracles keep the same properties green offline.
#
# Update this only after re-measuring on a fresh clone with network tests
# deselected - never raise it to make a red run green.
#
# Re-measured 2026-09-18 on a fresh clone after merging Sweden (sources/se):
# 480 passed, 185 skipped. The 18 new skips are exactly the Swedish tests
# gated on the gitignored lagen.nu mirror or the built output/se/ tree:
# sources/se/tests/test_artifact.py (2), test_scope.py (5),
# test_verify_pdf.py (5), tests/test_lex_adapter_se.py (6).
#
# 2026-10-15: 186 (+1) — the real-data MLR reg 40 id test in
# sources/uk/tests/test_clml.py, gated on the gitignored uksi-2017-692.xml.
#
# 2026-10-15: 189 (+3) — sources/eu/tests/test_rts_2018_389.py (2) and
# sources/fca/tests/test_cass15.py (1), gated on the gitignored RTS capture
# and CASS cache. Measured on a fresh clone.
#
# Raised to 860: the FCA guidance and JMLSG fixture PDFs are no longer committed (publisher licences bar
# redistribution), so every test that needs one skips via common/licensed_fixtures.py. The extra skips are exactly
# those tests. They run for anyone who places the PDFs listed in the two fixtures/README.md files.
# Raised to 891 (+31): the shared guidance tests are parametrized over every registered
# document, so each one adds a skip per licensed FCA/JMLSG document whose PDF is absent (and the fault-file test skips).
# Lowered to 596 (-295): the whole-document checks of every non-representative document, and the per-document test
# modules, moved to the `documents` tier and an exhaustive repeat or two to `slow` (pytest.ini; both deselected by default).
# Deselected tests are not skips, so every licensed FCA/JMLSG document they parametrised over no longer adds one here.
# 593 (-3): the poppler-dependent guidance tests moved to the documents tier (CI no longer installs poppler); the 3 that skipped for an absent licensed PDF are now deselected instead.
# 594 (+1): tests/test_lex_registry.py::test_every_cached_ie_and_au_instrument_is_classified_explicitly, gated on the
# gitignored output/ tree (it checks every cached ie/au instrument has a declared layer, #78).
# (#92: the bare-GDPR alias case runs from a tiny temp cache, so it adds no skip.)
# 598 (+4): tests/test_lex_get.py bare-paragraph cases for FG17/6 (2) and JMLSG Part I (2). Both are licensed PDFs, so
# output/guidance/ cannot be committed; the EBA ambiguity case runs from a committed excerpt under tests/fixtures/guidance/ (#102).
SKIP_BUDGET = 598

_COUNT_RE = re.compile(r"(\d+) (passed|failed|skipped|deselected|error|errors)")


def parse_summary(pytest_output: str) -> dict[str, int] | None:
    """Extract counts from pytest's final summary line.

    Returns a dict like {"passed": 383, "skipped": 160, ...} with any
    category absent from the summary defaulting to 0, or None if no
    recognizable summary line is present at all (collection/usage error).
    """
    last_line = None
    for line in pytest_output.splitlines():
        if _COUNT_RE.search(line) and ("=" in line or "in " in line):
            last_line = line
    if last_line is None:
        return None
    counts = {"passed": 0, "failed": 0, "skipped": 0, "deselected": 0, "error": 0}
    for number, label in _COUNT_RE.findall(last_line):
        key = "error" if label.startswith("error") else label
        counts[key] = int(number)
    return counts


def check_budget(counts: dict[str, int], budget: int) -> tuple[bool, str]:
    """Return (ok, message) for a parsed counts dict against `budget`."""
    if counts["failed"] or counts["error"]:
        return False, (
            f"suite reported failures/errors (failed={counts['failed']}, "
            f"error={counts['error']}) — not a skip-budget concern, but a red flag"
        )
    skipped = counts["skipped"]
    if skipped > budget:
        return False, f"skipped={skipped} exceeds budget={budget}"
    return True, f"skipped={skipped} within budget={budget}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # `--from FILE` reads the summary from a pytest run already saved to FILE
    # (CI runs the suite once and pipes it here) instead of re-running it.
    if len(argv) == 2 and argv[0] == "--from":
        output = Path(argv[1]).read_text(encoding="utf-8")
    else:
        output = _run_suite()

    counts = parse_summary(output)
    if counts is None:
        print("check_skip_budget: could not parse a pytest summary line", file=sys.stderr)
        return 2

    ok, message = check_budget(counts, SKIP_BUDGET)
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
