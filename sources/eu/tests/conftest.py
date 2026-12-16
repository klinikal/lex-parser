"""Test helpers local to sources/eu/ — kept self-contained rather than
in the shared tests/conftest.py, matching the sources/fca/ convention
(client code, docs, tests all live together)."""

from pathlib import Path

import pytest

from common.paths import OUTPUT_DIR


def require_source_document(path):
    """Skip cleanly if a source document hasn't been fetched, rather than
    failing with FileNotFoundError — see README Quick start for how to fetch one.
    """
    if not Path(path).exists():
        pytest.skip(f"{path} not fetched — see README Quick start")
    return path


def require_output_json(*slugs):
    """Skip cleanly if a regulation hasn't been converted yet (fetched AND
    run through sources.eu.export) — common.query reads output/, not
    source_documents/, so a fetched-but-unconverted regulation still needs
    this separate check.
    """
    for slug in slugs:
        if not (OUTPUT_DIR / f"{slug}.json").exists():
            pytest.skip(f"{OUTPUT_DIR / f'{slug}.json'} not found — run sources.eu.export first")
