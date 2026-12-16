"""Tests for scripts/check_skip_budget.py.

Covers the pure parsing/decision logic with synthetic pytest summary lines
(fast, no subprocess), plus one integration test that actually runs the
script against this repo's real tree to prove it exits 0 today.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_skip_budget import SKIP_BUDGET, check_budget, parse_summary

ROOT = Path(__file__).resolve().parent.parent


def test_parse_summary_extracts_all_categories():
    line = "383 passed, 160 skipped, 3 deselected, 1 warning in 0.55s"
    assert parse_summary(line) == {
        "passed": 383,
        "failed": 0,
        "skipped": 160,
        "deselected": 3,
        "error": 0,
    }


def test_parse_summary_handles_failed_and_errors():
    line = "10 passed, 2 failed, 1 error in 0.10s"
    counts = parse_summary(line)
    assert counts["failed"] == 2
    assert counts["error"] == 1


def test_parse_summary_returns_none_when_no_summary_present():
    assert parse_summary("collected 0 items\nno tests ran") is None


@pytest.mark.parametrize(
    "overrides,expected_ok,expected_in_message",
    [
        ({"skipped": 160}, True, None),
        ({"skipped": 161}, False, "161"),
        ({"failed": 1}, False, None),  # any failure fails, whatever the skip count
        ({"error": 1}, False, None),  # likewise any error
    ],
    ids=["at-limit", "one-over", "any-failure", "any-error"],
)
def test_check_budget(overrides, expected_ok, expected_in_message):
    counts = {"passed": 1, "failed": 0, "skipped": 0, "deselected": 0, "error": 0, **overrides}
    ok, message = check_budget(counts, budget=160)
    assert ok is expected_ok
    if expected_in_message:
        assert expected_in_message in message


@pytest.mark.batch_end
def test_script_runs_clean_on_this_tree():
    """Integration check: the script as invoked in CI, against the real
    tree, exits 0 today. If this goes red, the skip count has drifted or
    the suite has real failures — not a fixture to edit in this file.
    """
    result = subprocess.run(
        [sys.executable, "scripts/check_skip_budget.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"within budget={SKIP_BUDGET}" in result.stdout
