"""A Dutch parse that fails its gate is not served; an undated cache goes stale after STALE_DAYS."""

import json
from datetime import date, timedelta

import pytest

from sources.nl import fetch as fetch_module
from sources.nl import ingest as ingest_module
from sources.nl.tests.conftest import FIXTURE


def _cache(tmp_path, monkeypatch, zichtdatum, slug="BWBR0020368"):
    monkeypatch.setattr(fetch_module, "NL_SOURCE_DIR", tmp_path)
    (tmp_path / f"{slug}.xml").write_bytes(FIXTURE.read_bytes())
    fetch_module.meta_path(slug).write_text(json.dumps({"zichtdatum": zichtdatum}))


def test_a_recent_undated_cache_is_reused_and_reports_its_age(tmp_path, monkeypatch):
    when = (date.today() - timedelta(days=3)).isoformat()
    _cache(tmp_path, monkeypatch, when)
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("fresh enough: no network"))
    assert fetch_module.fetch("BWBR0020368").name == "BWBR0020368.xml"
    assert fetch_module.cache_age_days("BWBR0020368") == 3
    monkeypatch.setattr(ingest_module, "NL_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(ingest_module, "verify", lambda xml, data: [])
    result = ingest_module.ingest("BWBR0020368")
    assert result["status"] == "ok" and result["age_days"] == 3 and "3 day" in result["hint"]


def test_an_old_undated_cache_is_fetched_again(tmp_path, monkeypatch):
    old = (date.today() - timedelta(days=fetch_module.STALE_DAYS + 1)).isoformat()
    _cache(tmp_path, monkeypatch, old)
    assert fetch_module.is_stale("BWBR0020368")
    asked = []

    def download(url):
        asked.append(url)
        if "zoekservice" in url:
            from sources.nl.tests.test_nl import SRU

            return SRU.encode()
        return FIXTURE.read_bytes()

    monkeypatch.setattr(fetch_module, "_download", download)
    fetch_module.fetch("BWBR0020368")
    assert asked  # went to the network
    assert fetch_module.cache_age_days("BWBR0020368") == 0


def test_a_dated_cache_never_goes_stale(tmp_path, monkeypatch):
    _cache(tmp_path, monkeypatch, "2020-01-01", slug="BWBR0020368@2026-10-01")
    assert not fetch_module.is_stale("BWBR0020368@2026-10-01")
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("a dated toestand is fixed"))
    assert fetch_module.fetch("BWBR0020368", date="2026-10-01").exists()


def test_a_cache_with_no_readable_fetch_date_counts_as_stale(tmp_path, monkeypatch):
    _cache(tmp_path, monkeypatch, "not a date")
    assert fetch_module.is_stale("BWBR0020368")


def test_a_truncated_cached_toestand_is_reported_with_a_hint(tmp_path, monkeypatch):
    _cache(tmp_path, monkeypatch, date.today().isoformat())
    (tmp_path / "BWBR0020368.xml").write_bytes(FIXTURE.read_bytes()[:400])
    with pytest.raises(fetch_module.FetchFailed, match="re-fetch with force"):
        fetch_module.fetch("BWBR0020368")


def test_an_unreachable_bwb_serves_the_stale_cache_and_says_so(tmp_path, monkeypatch):
    old = (date.today() - timedelta(days=30)).isoformat()
    _cache(tmp_path, monkeypatch, old)

    def down(url):
        raise fetch_module.FetchUnreachable(f"{url} could not be reached: down")

    monkeypatch.setattr(fetch_module, "_download", down)
    monkeypatch.setattr(ingest_module, "NL_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(ingest_module, "verify", lambda xml, data: [])
    result = ingest_module.ingest("BWBR0020368")
    assert result["status"] == "ok" and result["stale"] is True and result["age_days"] == 30
    assert "could not be reached" in result["hint"]


def test_a_bad_fresh_download_still_fails_even_with_a_cache(tmp_path, monkeypatch):
    _cache(tmp_path, monkeypatch, (date.today() - timedelta(days=30)).isoformat())
    from sources.nl.tests.test_nl import SRU

    monkeypatch.setattr(fetch_module, "_download", lambda url: SRU.encode() if "zoekservice" in url else b"<toestand bwb-id=\"BWBR0020368\">cut")
    with pytest.raises(fetch_module.FetchFailed, match="not well-formed"):
        fetch_module.fetch("BWBR0020368")
