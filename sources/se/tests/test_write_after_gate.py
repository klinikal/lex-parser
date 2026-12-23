"""A Swedish parse that fails its gate is not served, and one stray file cannot take the source down."""

import json

import pytest

from gateway.adapters import se as se_adapter
from sources.se import ingest as ingest_module

DOC = "2017:630"
DATA = {"document": {"source_url": "https://lagen.nu/2017:630"}, "articles": [], "annexes": [], "graphics_omitted": 0}


@pytest.fixture
def se(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "SE_OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ingest_module, "find_in_mirror", lambda document_id, uri: {"uri": uri})
    monkeypatch.setattr(ingest_module, "to_json", lambda artifact, document_id: dict(DATA))
    monkeypatch.setattr(se_adapter, "SE_OUTPUT_DIR", tmp_path)
    return tmp_path


def test_failing_gate_does_not_replace_a_good_file(se, monkeypatch):
    monkeypatch.setattr(ingest_module, "check_se_document", lambda artifact, provisions: [])
    assert ingest_module.ingest(DOC)["status"] == "ok"
    served = se / "sfs-2017-630.json"
    before = served.read_bytes()

    monkeypatch.setattr(ingest_module, "to_json", lambda artifact, document_id: {**DATA, "preliminary": "changed"})
    monkeypatch.setattr(ingest_module, "check_se_document", lambda artifact, provisions: ["a node is unserved"])
    result = ingest_module.ingest(DOC, force=True)

    assert result["status"] == "gate_failed" and "unserved" in result["error"]
    assert result["path"].endswith("_failed/sfs-2017-630.json")
    assert served.read_bytes() == before
    assert se_adapter.documents() == [DOC]


def test_a_failed_document_is_not_reported_ok_on_the_next_call(se, monkeypatch):
    monkeypatch.setattr(ingest_module, "check_se_document", lambda artifact, provisions: ["x"])
    assert ingest_module.ingest(DOC)["status"] == "gate_failed"
    assert ingest_module.ingest(DOC)["status"] == "gate_failed"  # no early "ok" for a file that never passed
    assert not list(se.glob("*.json"))


def test_documents_skips_a_stray_file(se):
    (se / "sfs-2017-630.json").write_text(json.dumps(DATA))
    (se / "notes.json").write_text("{}")
    (se / "backup.json.bak").write_text("{}")
    assert se_adapter.documents() == [DOC]
    assert set(se_adapter.cache_paths()) == {DOC}
