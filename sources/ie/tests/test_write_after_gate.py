"""An Irish parse that fails its gate is not served: it goes to output/ie/_failed/ and never replaces a good file."""

import pytest

from sources.ie import fetch as fetch_module
from sources.ie import ingest as ingest_module
from sources.ie.tests.conftest import ACT_ENACTED, ACT_REVISED


def test_failing_gate_does_not_replace_a_good_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "IE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ingest_module, "check_ie_document", lambda *args, **kwargs: [])
    _data, problems, path = ingest_module.write_document(ACT_ENACTED, "act-2021-3")
    assert problems == [] and path == str(tmp_path / "act-2021-3.json")
    before = (tmp_path / "act-2021-3.json").read_bytes()

    monkeypatch.setattr(ingest_module, "check_ie_document", lambda *args, **kwargs: ["a word was dropped"])
    _data, problems, path = ingest_module.write_document(ACT_ENACTED, "act-2021-3")

    assert problems == ["a word was dropped"] and path.endswith("_failed/act-2021-3.json")
    assert (tmp_path / "act-2021-3.json").read_bytes() == before
    assert [p.name for p in tmp_path.glob("*.json")] == ["act-2021-3.json"]


def test_ingest_reports_gate_failed_and_serves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "IE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ingest_module, "fetch", lambda ref, force=False: ACT_ENACTED)
    monkeypatch.setattr(ingest_module, "check_ie_document", lambda *args, **kwargs: ["bad"])
    result = ingest_module.ingest("act/2021/3@enacted")
    assert result["status"] == "gate_failed" and result["error"] == "bad"
    assert not list(tmp_path.glob("*.json"))


def test_a_truncated_download_is_never_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    xml = ACT_ENACTED.read_bytes()
    monkeypatch.setattr(fetch_module, "_download", lambda url: xml[: len(xml) // 2])
    with pytest.raises(fetch_module.FetchFailed, match="not well-formed"):
        fetch_module.fetch("act/2021/3@enacted")
    assert not list(tmp_path.iterdir())


def test_a_cached_file_that_fails_validation_is_reported_with_a_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "IE_SOURCE_DIR", tmp_path)
    xml = ACT_REVISED.read_bytes()
    (tmp_path / "act-2010-6.revised.xml").write_bytes(xml[: len(xml) // 2])
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("no network without force"))
    with pytest.raises(fetch_module.FetchFailed, match="re-fetch with force"):
        fetch_module.fetch("act/2010/6")
