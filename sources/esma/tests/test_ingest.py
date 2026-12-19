"""fetch / ingest / regen for ESMA35-43-3448, against the committed fixture PDF (no network)."""

import importlib.util
import json
import shutil

import pytest

from sources.eba import fetch as eba_fetch
from sources.esma import fetch as fetch_module
from sources.esma import ingest as ingest_module
from sources.esma.documents import DOCUMENTS
from sources.esma.tests.conftest import FIXTURE

DOC = DOCUMENTS["esma35-43-3448"]
PDF_BYTES = FIXTURE.read_bytes()


def _dirs(tmp_path, monkeypatch):
    src = tmp_path / "src"
    monkeypatch.setattr(fetch_module, "ESMA_SOURCE_DIR", src)
    monkeypatch.setattr(ingest_module, "ESMA_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(eba_fetch, "_download", lambda url: PDF_BYTES)
    return src


@pytest.fixture(scope="module")
def ingested(tmp_path_factory):
    root = tmp_path_factory.mktemp("esma-ingested")
    with pytest.MonkeyPatch.context() as patch:
        _dirs(root, patch)
        result = ingest_module.ingest("ESMA35-43-3448")
    return root, result


def test_ingest_fetches_gates_and_writes_with_the_recorded_fetch_time(ingested):
    root, result = ingested
    assert result["status"] == "ok" and result["id"] == "esma35-43-3448"
    assert (root / "src" / "esma35-43-3448.pdf").read_bytes() == PDF_BYTES
    data = json.loads((root / "out" / "esma35-43-3448.json").read_text(encoding="utf-8"))
    assert data["document"]["retrieved_at"].endswith("Z")
    assert data["document"]["source_url"] == DOC.pdf_url and len(data["definitions"]) == 4


def test_a_page_that_is_not_a_pdf_is_never_cached(tmp_path, monkeypatch):
    src = _dirs(tmp_path, monkeypatch)
    monkeypatch.setattr(eba_fetch, "_download", lambda url: b"<html>cookie consent</html>")
    result = ingest_module.ingest("ESMA35-43-3448")
    assert result["status"] == "fetch_failed" and "not a PDF" in result["error"]
    assert not (src / "esma35-43-3448.pdf").exists() and not (tmp_path / "out").exists()


def test_a_failed_reingest_removes_the_previous_output(ingested, tmp_path, monkeypatch):
    root, result = ingested
    assert result["status"] == "ok"
    _dirs(tmp_path, monkeypatch)
    shutil.copytree(root / "src", tmp_path / "src")
    shutil.copytree(root / "out", tmp_path / "out")
    out = tmp_path / "out" / "esma35-43-3448.json"
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["something was dropped"])
    result = ingest_module.ingest("ESMA35-43-3448", force=True)
    assert result["status"] == "incomplete" and "something was dropped" in result["error"]
    assert not out.exists(), "a stale file would be served as the current parse"


@pytest.mark.documents
def test_regen_script_is_byte_identical_to_ingest_and_covers_both_publishers(ingested, tmp_path):
    root, result = ingested
    assert result["status"] == "ok"
    ingested_json = (root / "out" / "esma35-43-3448.json").read_bytes()
    spec = importlib.util.spec_from_file_location(
        "regen_guidance_outputs", FIXTURE.parents[4] / "scripts" / "regen_guidance_outputs.py")
    regen_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(regen_mod)
    shutil.copytree(root / "src", tmp_path / "srcroot" / "esma")
    snapshots = []
    for _ in range(2):
        assert regen_mod.regen(tmp_path / "srcroot", tmp_path / "regen") == (1, 0)
        snapshots.append((tmp_path / "regen" / "guidance" / "esma" / "esma35-43-3448.json").read_bytes())
    assert snapshots[0] == snapshots[1] == ingested_json


@pytest.mark.network
def test_real_fetch_is_the_pinned_fixture(tmp_path):
    path = fetch_module.fetch(DOC, force=True, directory=tmp_path)
    assert path.read_bytes() == PDF_BYTES
