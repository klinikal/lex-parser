"""Regression tests for two findings: an unvalidated
chapter_id flowing into a filesystem path let a caller write outside
the FCA cache directory via '../' segments, and crawl_sourcebook missed
the same dated-cache-corruption fix already applied to lookup.py's
single-chapter path."""

import pytest

import sources.fca.crawl as crawl_module
from sources.fca.crawl import InvalidChapterId, cached_chapter


@pytest.mark.parametrize(
    "malicious_chapter_id",
    [
        "../../../../etc/passwd",
        "cobs4/../../../../tmp/evil",
        "cobs4/..",
    ],
)
def test_path_traversal_chapter_id_is_rejected(malicious_chapter_id):
    with pytest.raises(InvalidChapterId):
        cached_chapter(malicious_chapter_id)


def test_valid_chapter_id_is_accepted():
    # doesn't raise, and stays confined under FCA_CACHE_DIR (returns None
    # since nothing's cached for this fictional id, not an error)
    assert cached_chapter("cobs4") is None or isinstance(cached_chapter("cobs4"), dict)


def test_oversized_chapter_id_is_rejected():
    with pytest.raises(InvalidChapterId):
        cached_chapter("a" * 65)


def test_crawl_sourcebook_with_timeline_date_never_caches(monkeypatch):
    discovered = []

    def fake_chapter_ids_for_sourcebook(name, tree=None, timeline_date=None):
        discovered.append((name, tree, timeline_date))
        return ["cobs1", "cobs2"]

    monkeypatch.setattr(crawl_module, "chapter_ids_for_sourcebook", fake_chapter_ids_for_sourcebook)
    calls = []

    def fake_crawl_chapter(chapter_id, timeline_date=None, cache=True):
        calls.append((chapter_id, timeline_date, cache))
        return {"provision": []}

    monkeypatch.setattr(crawl_module, "crawl_chapter", fake_crawl_chapter)
    monkeypatch.setattr(crawl_module.time, "sleep", lambda s: None)

    crawl_module.crawl_sourcebook("COBS", timeline_date="2027-01-01")

    assert calls == [
        ("cobs1", "2027-01-01", False),
        ("cobs2", "2027-01-01", False),
    ]
    assert discovered == [("COBS", None, "2027-01-01")]


def test_crawl_sourcebook_without_timeline_date_still_caches(monkeypatch):
    monkeypatch.setattr(
        crawl_module, "chapter_ids_for_sourcebook", lambda name, tree=None, timeline_date=None: ["cobs1"]
    )
    calls = []

    def fake_crawl_chapter(chapter_id, timeline_date=None, cache=True):
        calls.append((chapter_id, timeline_date, cache))
        return {"provision": []}

    monkeypatch.setattr(crawl_module, "crawl_chapter", fake_crawl_chapter)

    crawl_module.crawl_sourcebook("COBS")

    assert calls == [("cobs1", None, True)]
