"""The per-source documentation lint (scripts/gen-sources-index.py --check).

Fails if docs/sources.md is stale, a source README lacks valid front matter or a
template heading, its verbs differ from the adapter's CAPABILITIES, a declared
caller trap has no CLAUDE.md stub, or CLAUDE.md is over its word budget. Pure
file reads, no dependencies, so it runs in the default tier.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_source_docs_lint_and_index_are_current():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "gen-sources-index.py"), "--check"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
