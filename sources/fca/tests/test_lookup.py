"""Against the real output/fca/cobs/cobs4.json cache from the COBS 4
pilot crawl (2026-09-08) — real fixture, not synthetic, same discipline
as the EU/UK output fixtures. Plus mocked regression tests for two bugs:
timeline_date silently ignoring the cache, and
auth/rate-limit/server errors being swallowed into a misleading
ProvisionNotFound."""

import pytest

import sources.fca.lookup as lookup_module
from sources.fca.fetch import FcaAuthError, FcaRateLimited, FcaServerError
from sources.fca.lookup import ProvisionNotFound, lookup
from sources.fca.tests.conftest import require_fca_chapter


def test_lookup_known_provision():
    require_fca_chapter("cobs4")
    provision = lookup("COBS 4.12A.1")
    assert provision["ProvisionName"] == "COBS 4.12A.1"
    assert provision["ProvisionType"] == "Guidance"
    assert "restricted mass market investment" in provision["Content"]


def test_lookup_unknown_paragraph_in_real_chapter_raises():
    require_fca_chapter("cobs4")
    with pytest.raises(ProvisionNotFound):
        lookup("COBS 4.12A.999")


def test_timeline_date_bypasses_cache_and_is_never_written_to_it(monkeypatch):
    """Regression: a dated lookup used to silently read+return today's
    dateless cache instead of fetching the requested historical date."""

    def explode_if_cache_read(chapter_id):
        raise AssertionError("cache was read for a dated lookup")

    calls = []

    def fake_crawl_chapter(chapter_id, timeline_date=None, cache=True):
        calls.append((chapter_id, timeline_date, cache))
        return {
            "provision": [{"ProvisionName": "COBS 4.12A.1", "Content": "historical text"}]
        }

    monkeypatch.setattr(lookup_module, "cached_chapter", explode_if_cache_read)
    monkeypatch.setattr(lookup_module, "crawl_chapter", fake_crawl_chapter)

    provision = lookup("COBS 4.12A.1", timeline_date="2020-01-01")

    assert provision["Content"] == "historical text"
    assert calls == [("cobs4", "2020-01-01", False)]  # cache=False: never written either


def test_auth_error_propagates_instead_of_becoming_provision_not_found(monkeypatch):
    def raise_auth_error(chapter_id, timeline_date=None, cache=True):
        raise FcaAuthError("invalid token")

    monkeypatch.setattr(lookup_module, "cached_chapter", lambda chapter_id: None)
    monkeypatch.setattr(lookup_module, "crawl_chapter", raise_auth_error)

    with pytest.raises(FcaAuthError):
        lookup("COBS 4.12A.1")


@pytest.mark.parametrize("error_cls", [FcaAuthError, FcaRateLimited, FcaServerError])
def test_non_chapter_errors_never_trigger_tree_fallback(monkeypatch, error_cls):
    def raise_error(chapter_id, timeline_date=None, cache=True):
        if error_cls is FcaRateLimited:
            raise error_cls("rate limited", retry_after=1.0)
        raise error_cls("boom")

    def explode_if_tree_walked(citation_prefix):
        raise AssertionError("tree fallback should never run for this error class")

    monkeypatch.setattr(lookup_module, "cached_chapter", lambda chapter_id: None)
    monkeypatch.setattr(lookup_module, "crawl_chapter", raise_error)
    monkeypatch.setattr(lookup_module, "find_chapter_id_by_name", explode_if_tree_walked)

    with pytest.raises(error_cls):
        lookup("COBS 4.12A.1")
