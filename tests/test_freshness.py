"""Tests for common/freshness.py and scripts/check_freshness.py.

All fetches are mocked — this module makes zero real network calls. The
error-handling matrix (happy / primary-fail then
fallback-ok / both-fail / wrong-exception-caught) lives in
TestFetchUkLive and TestCheckOne below.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from common import freshness
from common.freshness import (
    FreshnessResult,
    LiveFetchFailed,
    ManifestEntry,
    ManifestError,
    check_one,
    fetch_uk_live,
    load_manifest,
    sha256_hex,
)

_CFS_PATH = Path(__file__).resolve().parent.parent / "scripts" / "check_freshness.py"
_spec = importlib.util.spec_from_file_location("check_freshness_cli", _CFS_PATH)
check_freshness_cli = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = check_freshness_cli
_spec.loader.exec_module(check_freshness_cli)


def _entry(**overrides):
    fields = dict(
        doc_id="uksi/2017/752",
        source="uk",
        name="The Payment Services Regulations 2017",
        source_url="https://www.legislation.gov.uk/uksi/2017/752/data.xml",
        fetched_at="2026-09-08T00:00:00Z",
        source_sha256=sha256_hex(b"<Legislation>original text</Legislation>"),
    )
    fields.update(overrides)
    return ManifestEntry(**fields)


# --- load_manifest -----------------------------------------------------


def test_load_manifest_missing_file_returns_empty_dict(tmp_path):
    assert load_manifest(tmp_path / "nope.json") == {}


def test_load_manifest_reads_a_valid_entry(tmp_path):
    entry = _entry()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({entry.doc_id: {
        "source": entry.source, "name": entry.name, "source_url": entry.source_url,
        "fetched_at": entry.fetched_at, "source_sha256": entry.source_sha256,
    }}))

    loaded = load_manifest(path)

    assert loaded == {entry.doc_id: entry}


def test_load_manifest_rejects_invalid_json(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text("{not json")
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_load_manifest_rejects_missing_required_field(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"uksi/2017/752": {"source": "uk", "name": "x"}}))
    with pytest.raises(ManifestError, match="missing required field"):
        load_manifest(path)


def test_load_manifest_skips_unknown_source_value_with_warning(tmp_path, caplog):
    path = tmp_path / "manifest.json"
    good = _entry()
    path.write_text(json.dumps({
        "bogus-doc": {
            "source": "mars", "name": "n", "source_url": "u",
            "fetched_at": "t", "source_sha256": "h",
        },
        good.doc_id: {
            "source": good.source, "name": good.name, "source_url": good.source_url,
            "fetched_at": good.fetched_at, "source_sha256": good.source_sha256,
        },
    }))

    with caplog.at_level("WARNING"):
        loaded = load_manifest(path)

    assert list(loaded) == [good.doc_id]
    assert "bogus-doc" in caplog.text and "mars" in caplog.text


# --- fetch_uk_live: the error-handling matrix ---------------------------


class TestFetchUkLive:
    def test_happy_path(self):
        entry = _entry()
        assert fetch_uk_live(entry, get=lambda url: b"payload") == b"payload"

    def test_primary_fail_then_fallback_ok(self, monkeypatch):
        entry = _entry(source_url="https://www.legislation.gov.uk/stale-path")
        calls = []

        def get(url):
            calls.append(url)
            if url == entry.source_url:
                raise LiveFetchFailed("primary 404")
            return b"fresh payload"

        monkeypatch.setattr(
            freshness, "resolve_uk",
            lambda doc_id: ("https://www.legislation.gov.uk/uksi/2017/752/data.xml", "slug"),
        )
        result = fetch_uk_live(entry, get=get)

        assert result == b"fresh payload"
        assert calls == [entry.source_url, "https://www.legislation.gov.uk/uksi/2017/752/data.xml"]

    def test_both_fail_raises_with_both_reasons(self, monkeypatch):
        entry = _entry()

        def get(url):
            raise LiveFetchFailed(f"failed: {url}")

        monkeypatch.setattr(
            freshness, "resolve_uk",
            lambda doc_id: ("https://www.legislation.gov.uk/uksi/2017/752/data.xml", "slug"),
        )
        with pytest.raises(LiveFetchFailed, match="primary fetch failed.*fallback fetch also failed"):
            fetch_uk_live(entry, get=get)

    def test_wrong_exception_is_not_caught(self):
        """A bug in the getter (anything other than LiveFetchFailed) must
        propagate, never be silently reported as unreachable."""
        def get(url):
            raise ValueError("not a fetch failure, a real bug")

        with pytest.raises(ValueError, match="not a fetch failure"):
            fetch_uk_live(_entry(), get=get)


# --- check_one -----------------------------------------------------------


class TestCheckOne:
    def test_current_when_hash_matches(self, monkeypatch):
        entry = _entry()
        monkeypatch.setitem(
            freshness.FETCHERS, "uk",
            lambda e: b"<Legislation>original text</Legislation>",
        )
        result = check_one(entry)
        assert isinstance(result, FreshnessResult)
        assert result.status == "current"
        assert result.checked_sha256 == entry.source_sha256

    def test_drifted_when_hash_differs(self, monkeypatch):
        entry = _entry()
        monkeypatch.setitem(freshness.FETCHERS, "uk", lambda e: b"amended text")
        result = check_one(entry)
        assert result.status == "drifted"
        assert result.checked_sha256 != entry.source_sha256

    def test_unreachable_when_fetch_fails(self, monkeypatch):
        entry = _entry()

        def failing(e):
            raise LiveFetchFailed("network down")

        monkeypatch.setitem(freshness.FETCHERS, "uk", failing)
        result = check_one(entry)
        assert result.status == "unreachable"
        assert result.checked_sha256 is None
        assert result.status != "current"  # never conflate unreachable with current

    def test_wrong_exception_from_fetcher_propagates(self, monkeypatch):
        def buggy(e):
            raise RuntimeError("a real bug in the fetcher, not a network failure")

        monkeypatch.setitem(freshness.FETCHERS, "uk", buggy)
        with pytest.raises(RuntimeError, match="a real bug"):
            check_one(_entry())

    def test_unregistered_source_raises_manifest_error(self):
        broken = ManifestEntry(
            doc_id="x", source="uk", name="n", source_url="u",
            fetched_at="t", source_sha256="h",
        )
        del freshness.FETCHERS["uk"]
        try:
            with pytest.raises(ManifestError, match="no fetcher registered"):
                check_one(broken)
        finally:
            freshness.FETCHERS["uk"] = fetch_uk_live


# --- CLI -------------------------------------------------------------


def _write_manifest(tmp_path, *entries):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({
        e.doc_id: {
            "source": e.source, "name": e.name, "source_url": e.source_url,
            "fetched_at": e.fetched_at, "source_sha256": e.source_sha256,
        } for e in entries
    }))
    return path


class TestCli:
    @pytest.mark.parametrize(
        "fetcher_result,expected_code,expected_status",
        [
            (b"<Legislation>original text</Legislation>", 0, "current"),
            (b"amended text", 1, "drifted"),
            # An unreachable source must never read as current.
            (LiveFetchFailed("network down"), 1, "unreachable"),
        ],
        ids=["current", "drifted", "unreachable"],
    )
    def test_exit_code_and_status_per_fetch_outcome(
        self, tmp_path, monkeypatch, capsys, fetcher_result, expected_code, expected_status
    ):
        manifest = _write_manifest(tmp_path, _entry())

        def fetcher(e):
            if isinstance(fetcher_result, Exception):
                raise fetcher_result
            return fetcher_result

        monkeypatch.setitem(freshness.FETCHERS, "uk", fetcher)

        code = check_freshness_cli.main(["--source", "uk", "--json", "--manifest", str(manifest)])

        assert code == expected_code
        payload = json.loads(capsys.readouterr().out.strip().splitlines()[0])
        assert payload["status"] == expected_status

    def test_exit_2_on_malformed_manifest(self, tmp_path, capsys):
        manifest = tmp_path / "manifest.json"
        manifest.write_text("{not json")

        code = check_freshness_cli.main(["--manifest", str(manifest)])

        assert code == 2
        assert "error" in capsys.readouterr().err

    def test_exit_2_when_fetcher_raises_unexpectedly(self, tmp_path, monkeypatch, capsys):
        entry = _entry()
        manifest = _write_manifest(tmp_path, entry)

        def buggy(e):
            raise RuntimeError("boom")

        monkeypatch.setitem(freshness.FETCHERS, "uk", buggy)

        code = check_freshness_cli.main(["--source", "uk", "--manifest", str(manifest)])

        assert code == 2
        assert "boom" in capsys.readouterr().err

    def test_empty_manifest_is_exit_0_not_an_error(self, tmp_path, capsys):
        manifest = tmp_path / "manifest.json"
        manifest.write_text("{}")

        code = check_freshness_cli.main(["--manifest", str(manifest)])

        assert code == 0
        assert capsys.readouterr().out == ""

    def test_eu_excluded_by_default(self, tmp_path, capsys):
        eu_entry = _entry(
            doc_id="32023R1114", source="eu", name="MiCA",
            source_url="https://eur-lex.europa.eu/x",
        )
        manifest = _write_manifest(tmp_path, eu_entry)

        code = check_freshness_cli.main(["--manifest", str(manifest)])

        assert code == 0
        assert capsys.readouterr().out == ""

    def test_source_filter_selects_only_that_source(self, tmp_path, monkeypatch, capsys):
        uk_entry = _entry()
        fca_entry = _entry(
            doc_id="cobs4", source="fca", name="COBS 4",
            source_url="cobs4", source_sha256=sha256_hex(b"fca-baseline"),
        )
        manifest = _write_manifest(tmp_path, uk_entry, fca_entry)
        monkeypatch.setitem(
            freshness.FETCHERS, "uk",
            lambda e: b"<Legislation>original text</Legislation>",
        )

        code = check_freshness_cli.main(["--source", "uk", "--json", "--manifest", str(manifest)])

        assert code == 0
        lines = capsys.readouterr().out.strip().splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0])["doc_id"] == uk_entry.doc_id


class _FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def body(self):
        return self._body


class _FakePage:
    def __init__(self, response, dom):
        self._response = response
        self._dom = dom

    def goto(self, url, timeout=None, wait_until=None):
        return self._response

    def content(self):
        return self._dom


def _fake_playwright(monkeypatch, response, dom="<html>rendered</html>"):
    """Stand in for sync_playwright() so fetch_eu_live can be exercised
    without a browser. Returns the calls the fetcher is allowed to make."""

    class _Browser:
        def new_page(self):
            return _FakePage(response, dom)

        def close(self):
            pass

    class _Chromium:
        def launch(self):
            return _Browser()

    class _Playwright:
        chromium = _Chromium()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    module = type(sys)("playwright.sync_api")
    module.sync_playwright = lambda: _Playwright()
    module.Error = RuntimeError
    monkeypatch.setitem(sys.modules, "playwright.sync_api", module)


class TestFetchEuLive:
    """The EU fetcher drives a real browser, so its failure modes are the
    ones a browser hides: a challenge/error page renders fine and looks
    like content."""

    def _entry(self):
        return _entry(
            doc_id="32023R1114",
            source="eu",
            name="MiCA",
            source_url="https://eur-lex.europa.eu/x",
        )

    def test_waf_challenge_is_unreachable_not_drifted(self, monkeypatch):
        # The WAF answers 202 with an empty body. Hashing that would report
        # the document as changed; it hasn't, we just couldn't read it.
        _fake_playwright(monkeypatch, _FakeResponse(202, b""))
        with pytest.raises(LiveFetchFailed) as caught:
            freshness.fetch_eu_live(self._entry())
        assert "202" in str(caught.value)

    @pytest.mark.parametrize("status", [404, 500])
    def test_non_200_is_unreachable(self, monkeypatch, status):
        _fake_playwright(monkeypatch, _FakeResponse(status, b"<html>error</html>"))
        with pytest.raises(LiveFetchFailed) as caught:
            freshness.fetch_eu_live(self._entry())
        assert str(status) in str(caught.value)

    def test_missing_response_is_unreachable(self, monkeypatch):
        _fake_playwright(monkeypatch, None)
        with pytest.raises(LiveFetchFailed):
            freshness.fetch_eu_live(self._entry())

    def test_200_returns_the_response_bytes(self, monkeypatch):
        _fake_playwright(monkeypatch, _FakeResponse(200, b"<html>canonical</html>"))
        assert freshness.fetch_eu_live(self._entry()) == b"<html>canonical</html>"

    def test_response_bytes_win_over_the_rendered_dom(self, monkeypatch):
        # The whole point: page.content() is the post-JS DOM and differs from
        # the bytes on the wire. Hashing the DOM would false-drift on every
        # run even though the served document never changed.
        _fake_playwright(
            monkeypatch,
            _FakeResponse(200, b"<html>canonical</html>"),
            dom="<html><body>rewritten by scripts</body></html>",
        )
        assert freshness.fetch_eu_live(self._entry()) == b"<html>canonical</html>"

    def test_unchanged_bytes_hash_to_the_recorded_baseline(self, monkeypatch):
        body = b"<html>canonical</html>"
        _fake_playwright(monkeypatch, _FakeResponse(200, body))
        fetched = freshness.fetch_eu_live(self._entry())
        assert hashlib.sha256(fetched).hexdigest() == hashlib.sha256(body).hexdigest()
