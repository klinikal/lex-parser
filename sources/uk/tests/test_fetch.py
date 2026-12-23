"""Fetch is deliberately plain urllib — legislation.gov.uk serves data.xml
with no WAF challenge, unlike EUR-Lex which needs a real browser. Network
tests are marked and skipped by default."""

import http.client
import urllib.error
from unittest.mock import MagicMock

import pytest

from sources.uk.fetch import FetchFailed, FetchNotFound, fetch


def test_user_agent_identifies_lex_parser():
    from sources.uk.fetch import _USER_AGENT

    assert _USER_AGENT == "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"


def test_returns_cache_without_network_when_already_fetched(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    cache_dir = tmp_path / "uk"
    cache_dir.mkdir()
    cached = cache_dir / "uksi-2017-752.xml"
    cached.write_text("<Legislation/>", encoding="utf-8")
    monkeypatch.setattr(f, "UK_SOURCE_DIR", cache_dir)

    def explode(*a, **k):
        raise AssertionError("network was hit despite a warm cache")

    monkeypatch.setattr(f, "_download", explode)
    assert fetch("uksi/2017/752") == cached


def test_force_refetches_even_when_cached(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    cache_dir = tmp_path / "uk"
    cache_dir.mkdir()
    (cache_dir / "uksi-2017-752.xml").write_text("stale", encoding="utf-8")
    monkeypatch.setattr(f, "UK_SOURCE_DIR", cache_dir)
    monkeypatch.setattr(f, "_download", lambda url: b"<Legislation>fresh</Legislation>")

    path = fetch("uksi/2017/752", force=True)
    assert path.read_text(encoding="utf-8") == "<Legislation>fresh</Legislation>"


def test_404_becomes_FetchNotFound(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")

    def not_found(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    monkeypatch.setattr(f, "_download", not_found)
    with pytest.raises(FetchNotFound):
        fetch("uksi/2017/999999")


def test_other_http_error_becomes_FetchFailed(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")

    def server_error(url):
        raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)

    monkeypatch.setattr(f, "_download", server_error)
    with pytest.raises(FetchFailed):
        fetch("uksi/2017/752")


@pytest.mark.parametrize(
    "error",
    [
        http.client.IncompleteRead(b"<Legislation>", 100),
        http.client.HTTPException("invalid response"),
        ConnectionResetError("connection reset"),
        TimeoutError("read timed out"),
    ],
)
def test_read_error_becomes_FetchFailed(tmp_path, monkeypatch, error):
    import sources.uk.fetch as f

    cache_dir = tmp_path / "uk"
    monkeypatch.setattr(f, "UK_SOURCE_DIR", cache_dir)
    response = MagicMock()
    response.__enter__.return_value.read.side_effect = error
    monkeypatch.setattr(f.urllib.request, "urlopen", lambda *args, **kwargs: response)

    with pytest.raises(FetchFailed, match="could not be read") as failure:
        fetch("uksi/2017/752")

    assert failure.value.__cause__ is error
    assert not cache_dir.exists()


def test_rejects_a_response_that_is_not_clml(tmp_path, monkeypatch):
    """A 200 carrying an error page must fail loudly, not be cached as if
    it were legislation."""
    import sources.uk.fetch as f

    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")
    monkeypatch.setattr(f, "_download", lambda url: b"<html><body>Error</body></html>")
    with pytest.raises(FetchFailed):
        fetch("uksi/2017/752")
    assert not (tmp_path / "uk" / "uksi-2017-752.xml").exists()


def test_dated_and_current_versions_never_share_a_cache_file(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    cache_dir = tmp_path / "uk"
    monkeypatch.setattr(f, "UK_SOURCE_DIR", cache_dir)
    urls = []

    def download(url):
        urls.append(url)
        ident = url.removesuffix("/data.xml").replace("https://www.", "http://")
        return b'<Legislation xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier>' + ident.encode() + b"</dc:identifier></Legislation>"

    monkeypatch.setattr(f, "_download", download)
    current = fetch("ukpga/2007/3")
    dated = fetch("ukpga/2007/3", date="2026-03-01")
    assert current.name == "ukpga-2007-3.xml"
    assert dated.name == "ukpga-2007-3@2026-03-01.xml"
    assert urls == [
        "https://www.legislation.gov.uk/ukpga/2007/3/data.xml",
        "https://www.legislation.gov.uk/ukpga/2007/3/2026-03-01/data.xml",
    ]
    assert b"2026-03-01" not in current.read_bytes()


def test_a_dated_404_fails_loudly_and_caches_nothing(tmp_path, monkeypatch):
    import sources.uk.fetch as f

    monkeypatch.setattr(f, "UK_SOURCE_DIR", tmp_path / "uk")

    def not_found(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    monkeypatch.setattr(f, "_download", not_found)
    with pytest.raises(FetchNotFound):
        fetch("ukpga/2007/3", date="1900-01-01")
    assert not (tmp_path / "uk").exists()


@pytest.mark.network
def test_real_fetch():
    path = fetch("uksi/2017/752", force=True)
    assert path.exists()
    assert path.stat().st_size > 1_000_000
    assert path.read_text(encoding="utf-8").lstrip().startswith("<Legislation")
