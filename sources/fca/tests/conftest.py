"""Test helpers local to sources/fca/ — kept self-contained rather than
in the shared tests/conftest.py, matching this folder's own convention
(client code, docs, tests, cache all live together)."""

import pytest

from sources.fca.citation import sourcebook_of
from sources.fca.crawl import FCA_CACHE_DIR


def require_fca_chapter(*chapter_ids):
    """Skip cleanly if an FCA Handbook chapter hasn't been crawled yet."""
    for chapter_id in chapter_ids:
        path = FCA_CACHE_DIR / sourcebook_of(chapter_id) / f"{chapter_id}.json"
        if not path.exists():
            pytest.skip(f"{path} not found — run sources/fca/scripts/ingest.py {chapter_id} first")
