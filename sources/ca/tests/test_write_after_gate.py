"""A Canadian parse that fails its gate is not served: it goes to output/ca/_failed/ and never replaces a good file."""

import pytest

from sources.ca import fetch as fetch_module
from sources.ca import ingest as ingest_module
from sources.ca.tests.test_ca import FIXTURE

DOC_ID = "SOR-2002-184"


def test_failing_gate_does_not_replace_a_good_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "CA_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ingest_module, "check_ca_document", lambda *args: [])
    assert ingest_module.write_document(FIXTURE, DOC_ID)["status"] == "ok"
    served = next(tmp_path.glob("*.json"))
    before = served.read_bytes()

    monkeypatch.setattr(ingest_module, "check_ca_document", lambda *args: ["a section was dropped"])
    result = ingest_module.write_document(FIXTURE, DOC_ID)

    assert result["status"] == "gate_failed" and "dropped" in result["error"]
    assert result["path"] == str(tmp_path / "_failed" / served.name)
    assert served.read_bytes() == before
    assert [p.name for p in tmp_path.glob("*.json")] == [served.name]


def test_a_truncated_download_is_never_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "CA_SOURCE_DIR", tmp_path)
    xml = FIXTURE.read_bytes()
    monkeypatch.setattr(fetch_module, "head_commit", lambda: "a" * 40)
    monkeypatch.setattr(fetch_module, "_download", lambda url: xml[: len(xml) // 2])
    with pytest.raises(fetch_module.FetchFailed, match="not well-formed"):
        fetch_module.fetch("SOR/2002-184")
    assert not list(tmp_path.iterdir())


def test_a_cached_file_that_fails_validation_is_reported_with_a_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "CA_SOURCE_DIR", tmp_path)
    target = tmp_path / f"{fetch_module.stem(DOC_ID)}.xml"
    target.write_bytes(FIXTURE.read_bytes()[:500])
    fetch_module.meta_path(target).write_text("{}")
    with pytest.raises(fetch_module.FetchFailed, match="re-fetch with force"):
        fetch_module.fetch("SOR/2002-184")
