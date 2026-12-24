"""fetch / ingest / regen for the Approach Document, against the committed fixture PDF.

No test here touches the network except the one marked `network`."""

import hashlib
import json
import subprocess
import sys
import urllib.error

import pytest

from sources.fca_guidance import fetch as fetch_module
from sources.fca_guidance import ingest as ingest_module
from sources.fca_guidance.documents import DOCUMENTS, UnresolvableReference, resolve
from sources.fca_guidance.tests.conftest import FIXTURE

DOC = DOCUMENTS["fca-payments-approach"]
PDF_BYTES = FIXTURE.read_bytes() if FIXTURE.exists() else b""  # absent: every test here is skipped by the conftest
ROOT = FIXTURE.parents[4]


def test_the_publisher_is_recognised_from_the_reference_in_any_spelling():
    for ref in ("fca-payments-approach", " FCA-Payments-Approach ", "Payment Services and Electronic Money – Our Approach", "fca-fg17-6"):
        assert resolve(ref) is DOC
    assert resolve("CP26/38") is DOCUMENTS["fca-cp26-38"] and resolve("cp 26 38") is DOCUMENTS["fca-cp26-38"]
    for ref in ("EBA/GL/2022/15", "", "COBS 4.12A.1", "CP26/99", "FG17/7", "FG17/6", "fg17-6", "FG 17 6", "FG17-6", "fca fg17 6"):
        with pytest.raises(UnresolvableReference):
            resolve(ref)


def test_fetch_refuses_a_response_that_is_not_a_pdf(tmp_path, monkeypatch):
    for body in (b"<html><body>Access denied</body></html>", b"", PDF_BYTES[:5000]):
        monkeypatch.setattr(fetch_module, "_download", lambda url, b=body: b)
        with pytest.raises(fetch_module.FetchFailed):
            fetch_module.fetch(DOC, directory=tmp_path)
        assert list(tmp_path.iterdir()) == []


def test_fetch_caches_records_meta_and_then_never_hits_the_network(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(fetch_module, "_download", lambda url: calls.append(url) or PDF_BYTES)
    path = fetch_module.fetch(DOC, directory=tmp_path)
    assert path.read_bytes() == PDF_BYTES and calls == [DOC.pdf_url]
    meta = fetch_module.read_meta(DOC, tmp_path)
    assert meta["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest() and meta["retrieved_at"].endswith("Z")
    fetch_module.fetch(DOC, directory=tmp_path)
    assert len(calls) == 1


def test_fetch_error_mapping(tmp_path, monkeypatch):
    def http(code):
        def raiser(url):
            raise urllib.error.HTTPError(url, code, "x", {}, None)
        return raiser

    monkeypatch.setattr(fetch_module, "_download", http(404))
    with pytest.raises(fetch_module.FetchNotFound):
        fetch_module.fetch(DOC, directory=tmp_path)
    monkeypatch.setattr(fetch_module, "_download", http(503))
    with pytest.raises(fetch_module.FetchFailed):
        fetch_module.fetch(DOC, directory=tmp_path)
    assert list(tmp_path.iterdir()) == []


def _dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "FCA_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest_module, "FCA_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(fetch_module, "_download", lambda url: PDF_BYTES)


def test_ingest_writes_after_the_gate_and_rebuild_is_byte_identical(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    result = ingest_module.ingest("fca-payments-approach")
    assert result["status"] == "ok", result
    out = tmp_path / "out" / "fca-payments-approach.json"
    first = out.read_bytes()
    data = json.loads(first)
    assert data["document"]["retrieved_at"].endswith("Z") and data["document"]["issuer"] == "FCA"
    out.unlink()
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("network hit"))
    assert ingest_module.ingest("fca-payments-approach")["status"] == "ok"
    assert out.read_bytes() == first


def test_regen_is_byte_identical_to_ingest_run_twice(tmp_path, monkeypatch):
    import importlib

    _dirs(tmp_path, monkeypatch)
    assert ingest_module.ingest("fca-payments-approach")["status"] == "ok"
    ingested = (tmp_path / "out" / "fca-payments-approach.json").read_bytes()
    regen_mod = importlib.import_module("sources.fca_guidance.scripts.regen")
    (tmp_path / "srcroot").mkdir()
    (tmp_path / "src").rename(tmp_path / "srcroot" / "fca_guidance")
    snapshots = []
    for _ in range(2):
        assert regen_mod.regen(tmp_path / "srcroot", tmp_path / "regen") == (1, 0)
        snapshots.append((tmp_path / "regen" / "guidance" / "fca" / "fca-payments-approach.json").read_bytes())
    assert snapshots[0] == snapshots[1] == ingested


def test_a_document_failing_the_gate_is_not_written_and_the_served_file_is_kept(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    assert ingest_module.ingest("fca-payments-approach")["status"] == "ok"
    out = tmp_path / "out" / "fca-payments-approach.json"
    served = out.read_bytes()
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["something was dropped"])
    result = ingest_module.ingest("fca-payments-approach", force=True)
    assert result["status"] == "incomplete" and "something was dropped" in result["error"]
    assert result["kept_existing"] is True and out.read_bytes() == served


def test_a_truncated_body_region_is_caught_by_the_pinned_paragraph_count(tmp_path):
    from dataclasses import replace

    short = replace(DOC, layout=replace(DOC.layout, last_page=270, footnote_count=None))
    result = ingest_module.write_output(short, FIXTURE, tmp_path)
    assert result["status"] == "incomplete"
    assert "numbered paragraphs parsed, the registry pins 1452" in result["error"], result
    assert not (tmp_path / "fca-payments-approach.json").exists()


def test_a_wrong_footnote_count_fails_the_run(tmp_path):
    from dataclasses import replace

    wrong = replace(DOC, layout=replace(DOC.layout, footnote_count=35))
    result = ingest_module.write_output(wrong, FIXTURE, tmp_path)
    assert result["status"] == "error" and "36 footnotes found, the layout declares 35" in result["error"], result


def test_unknown_reference_is_an_error_status_not_a_raise():
    result = ingest_module.ingest("FG99/9")
    assert result["status"] == "error" and result["path"] is None


def test_the_cli_prints_json(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "LEXPARSER_SOURCE_DIR": str(tmp_path / "s"), "LEXPARSER_OUTPUT_DIR": str(tmp_path / "o"),
           "PYTHONPATH": str(ROOT)}
    done = subprocess.run([sys.executable, "-m", "sources.fca_guidance.scripts.ingest", "FG99/9"],
                          capture_output=True, text=True, env=env, cwd=ROOT)
    result = json.loads(done.stdout)
    assert done.returncode == 1 and result["status"] == "error" and isinstance(result["error"], str)


def test_regen_with_nothing_fetched_exits_non_zero(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "LEXPARSER_SOURCE_DIR": str(tmp_path / "s"), "LEXPARSER_OUTPUT_DIR": str(tmp_path / "o"),
           "PYTHONPATH": str(ROOT)}
    done = subprocess.run([sys.executable, "-m", "sources.fca_guidance.scripts.regen"],
                          capture_output=True, text=True, env=env, cwd=ROOT)
    assert done.returncode == 1 and "NOTHING REGENERATED" in done.stderr, (done.returncode, done.stderr)


def test_the_missing_poppler_tools_fail_loudly(tmp_path, monkeypatch):
    from sources.fca_guidance import extract

    monkeypatch.setenv("PATH", str(tmp_path))
    result = ingest_module.write_output(DOC, FIXTURE, tmp_path / "out")
    assert result["status"] == "error" and "install poppler-utils" in result["error"], result
    with pytest.raises(extract.PopplerMissing):
        extract.read_pages(FIXTURE, 3, 3)


@pytest.mark.network
def test_real_fetch_is_the_pinned_fixture(tmp_path):
    path = fetch_module.fetch(DOC, force=True, directory=tmp_path)
    assert path.read_bytes()[:4] == b"%PDF"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == hashlib.sha256(PDF_BYTES).hexdigest()
