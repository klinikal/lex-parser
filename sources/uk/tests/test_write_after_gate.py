"""A UK parse that fails its gate is not served: it goes to output/uk/_failed/ and never replaces a good file."""

import json
import urllib.error

import pytest

import sources.uk.fetch as fetch_module
import sources.uk.ingest as ingest_module

from sources.uk.tests.conftest import UK_FIXTURES_DIR

XML = UK_FIXTURES_DIR / "invariants-e2e.xml"


@pytest.fixture
def uk(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "UK_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(ingest_module, "fetch", lambda *args, **kwargs: XML)
    return tmp_path / "out"


def test_failing_gate_does_not_replace_a_good_file(uk, monkeypatch):
    monkeypatch.setattr(ingest_module, "check_uk_document", lambda *args: [])
    good = ingest_module.ingest("ukpga/2000/1")
    assert good["status"] == "ok"
    served = uk / "ukpga-2000-1.json"
    before = served.read_bytes()

    monkeypatch.setattr(ingest_module, "check_uk_document", lambda *args: ["a provision was dropped"])
    bad = ingest_module.ingest("ukpga/2000/1", force=True)

    assert bad["status"] == "gate_failed" and "dropped" in bad["error"]
    assert bad["path"].endswith("_failed/ukpga-2000-1.json")
    assert served.read_bytes() == before  # the complete parse is untouched
    assert [p.name for p in uk.glob("*.json")] == ["ukpga-2000-1.json"]  # what the gateway lists
    assert json.loads((uk / "_failed" / "ukpga-2000-1.json").read_text(encoding="utf-8"))["articles"]


def test_a_later_pass_clears_the_stale_failure(uk, monkeypatch):
    monkeypatch.setattr(ingest_module, "check_uk_document", lambda *args: ["x"])
    assert ingest_module.ingest("ukpga/2000/1")["status"] == "gate_failed"
    assert not list(uk.glob("*.json"))  # nothing served from a failing parse
    monkeypatch.setattr(ingest_module, "check_uk_document", lambda *args: [])
    assert ingest_module.ingest("ukpga/2000/1")["status"] == "ok"
    assert not (uk / "_failed" / "ukpga-2000-1.json").exists()


def test_an_unexpected_exception_is_logged_with_its_traceback(uk, monkeypatch, caplog):
    def boom(path):
        raise KeyError("surprise")

    monkeypatch.setattr(ingest_module, "to_json", boom)
    result = ingest_module.ingest("ukpga/2000/1")
    assert result["status"] == "error" and "KeyError" in result["error"]
    assert any(record.exc_info and record.exc_info[0] is KeyError for record in caplog.records)


# --- fetch: validation and retry, with a fake transport (no network, no real sleep) ---

CLML = b'<Legislation xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier>http://www.legislation.gov.uk/ukpga/2000/1</dc:identifier></Legislation>'


@pytest.fixture
def fake_net(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "UK_SOURCE_DIR", tmp_path / "src")
    naps = []
    monkeypatch.setattr("common.fetching.time.sleep", naps.append)
    return naps


def test_a_truncated_download_is_never_cached(fake_net, monkeypatch, tmp_path):
    monkeypatch.setattr(fetch_module, "_download", lambda url: CLML[:-30])
    with pytest.raises(fetch_module.FetchFailed, match="not well-formed"):
        fetch_module.fetch("ukpga/2000/1")
    assert not (tmp_path / "src").exists() or not list((tmp_path / "src").iterdir())


def test_a_cached_file_that_fails_validation_is_reported_with_a_hint(fake_net, monkeypatch, tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ukpga-2000-1.xml").write_bytes(CLML[:-30])
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("must not fetch without force"))
    with pytest.raises(fetch_module.FetchFailed, match="re-fetch with force"):
        fetch_module.fetch("ukpga/2000/1")
    # force replaces it
    monkeypatch.setattr(fetch_module, "_download", lambda url: CLML)
    assert fetch_module.fetch("ukpga/2000/1", force=True).read_bytes() == CLML


def test_a_transient_failure_is_retried_with_backoff(fake_net, monkeypatch):
    calls = []

    def flaky(url):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 503, "Unavailable", {}, None)
        return CLML

    monkeypatch.setattr(fetch_module, "_download", flaky)
    assert fetch_module.fetch("ukpga/2000/1").read_bytes() == CLML
    assert len(calls) == 3 and fake_net == [1.0, 4.0]


def test_a_404_is_not_retried(fake_net, monkeypatch):
    calls = []

    def missing(url):
        calls.append(url)
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    monkeypatch.setattr(fetch_module, "_download", missing)
    with pytest.raises(fetch_module.FetchNotFound):
        fetch_module.fetch("ukpga/2000/1")
    assert len(calls) == 1 and fake_net == []


def test_retries_are_bounded(fake_net, monkeypatch):
    monkeypatch.setattr(fetch_module, "_download", lambda url: (_ for _ in ()).throw(TimeoutError("slow")))
    with pytest.raises(fetch_module.FetchFailed, match="could not be read"):
        fetch_module.fetch("ukpga/2000/1")
    assert len(fake_net) == 2
