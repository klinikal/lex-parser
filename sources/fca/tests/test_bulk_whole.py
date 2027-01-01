"""Whole-Handbook checks against a real snapshot. Set FCA_SNAPSHOT_DIR to a pulled snapshot; skips otherwise."""

import os
import tempfile
from pathlib import Path

import pytest

from sources.fca import bulk

pytestmark = pytest.mark.slow

_DIR = os.environ.get("FCA_SNAPSHOT_DIR")


@pytest.mark.skipif(not _DIR, reason="FCA_SNAPSHOT_DIR not set")
def test_every_provision_and_glossary_term_is_loaded():
    with tempfile.TemporaryDirectory() as out:
        result = bulk.load(Path(_DIR), Path(out))
        counts = result["counts"]
        older = sum(len(s["dropped"]) for row in counts["sourcebooks"].values() for s in row["superseded"])
        assert counts["totals"]["snapshot_provisions"] == counts["totals"]["loaded_provisions"] + older
        for name, row in counts["sourcebooks"].items():
            assert not any("UNEXPLAINED" in d for d in row["differences"]), name
        assert counts["glossary"]["snapshot_terms"] == counts["glossary"]["loaded_terms"]
        assert bulk.load(Path(_DIR), Path(out), dry_run=True)["would_write"] == []  # a second run changes nothing
