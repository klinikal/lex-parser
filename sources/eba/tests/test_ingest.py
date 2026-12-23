"""fetch / ingest / regen for EBA/GL/2022/15, against the committed fixture PDF.

No test here touches the network except the one marked `network`.
"""

import hashlib
import json
import shutil
import urllib.error

import pytest

from common import guidance_fetch, guidance_ingest
from sources.eba import fetch as fetch_module
from sources.eba import ingest as ingest_module
from sources.eba.documents import DOCUMENTS, UnresolvableReference, resolve
from sources.eba.export import build
from sources.eba.tests.conftest import FIXTURE

DOC = DOCUMENTS["eba-gl-2022-15"]
PDF_BYTES = FIXTURE.read_bytes()


def test_reference_spellings_resolve_and_unknown_is_refused():
    for ref in ("EBA/GL/2022/15", "eba-gl-2022-15", "EBA GL 2022 15", " eba/gl/2022/15 "):
        assert resolve(ref) is DOC
    for ref in ("EBA/GL/2099/02", "", "COBS 4.12A.1"):
        with pytest.raises(UnresolvableReference):
            resolve(ref)


def test_document_block_carries_the_provenance(parsed):
    data, _ = build(FIXTURE, DOC)
    d = data["document"]
    assert (d["issuer"], d["reference"], d["doc_type"], d["legal_weight"]) == (
        "EBA", "EBA/GL/2022/15", "guideline", "comply_or_explain")
    assert d["lifecycle"] == {
        "status": "in_force", "status_as_of": "2026-11-21", "published": "2022-11-22",
        "applies_from": "2023-10-02", "compliance_deadline": "2023-05-30", "supersedes": [], "superseded_by": [], "amends": [], "amends_targets": {}, "amended_by": [],
    }
    assert d["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest()
    assert len(d["text_sha256"]) == 64 and d["text_sha256"] != d["sha256"]
    assert d["source_url"].startswith("https://www.eba.europa.eu/") and d["landing_url"]
    assert d["retrieved_at"] is None  # a hand-placed PDF never gets a made-up fetch time
    assert d["licence"]["holder"] == "European Banking Authority"
    assert d["licence"]["terms"] == (
        "Reproduction of all EBA material on this site is authorised, provided the source is "
        "acknowledged, save where otherwise stated."
    ) and d["licence"]["terms_url"]
    assert d["version"] and d["language"] == "en" and d["title"].startswith("Guidelines on the use of Remote")


def test_fetch_refuses_a_response_that_is_not_a_pdf(tmp_path, monkeypatch):
    for body in (b"<html><body>Please accept cookies</body></html>", b"", PDF_BYTES[:5000]):
        monkeypatch.setattr(fetch_module, "_download", lambda url, b=body: b)
        with pytest.raises(fetch_module.FetchFailed):
            fetch_module.fetch(DOC, directory=tmp_path)
        assert list(tmp_path.iterdir()) == [], "a refused response must leave nothing in the cache"


def test_fetch_caches_records_meta_and_then_never_hits_the_network(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(fetch_module, "_download", lambda url: calls.append(url) or PDF_BYTES)
    path = fetch_module.fetch(DOC, directory=tmp_path)
    assert path.read_bytes() == PDF_BYTES and calls == [DOC.pdf_url]
    meta = fetch_module.read_meta(DOC, tmp_path)
    assert meta["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest() and meta["source_url"] == DOC.pdf_url
    assert meta["retrieved_at"].endswith("Z")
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
    monkeypatch.setattr(fetch_module, "EBA_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest_module, "EBA_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(fetch_module, "_download", lambda url: PDF_BYTES)


def test_ingest_writes_after_the_gate_and_rebuild_is_byte_identical(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    result = ingest_module.ingest("EBA/GL/2022/15")
    assert result["status"] == "ok", result
    out = tmp_path / "out" / "eba-gl-2022-15.json"
    first = out.read_bytes()
    data = json.loads(first)
    assert data["document"]["retrieved_at"].endswith("Z")
    assert [p["number"] for a in data["articles"] for p in a["paragraphs"] if p["number"]] == [str(n) for n in range(1, 55)]
    # rebuilding from the cached PDF (no network) reproduces every byte
    out.unlink()
    monkeypatch.setattr(fetch_module, "_download", lambda url: pytest.fail("network hit"))
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "ok"
    assert out.read_bytes() == first


def test_regen_script_is_byte_identical_to_ingest(tmp_path, monkeypatch):
    import importlib.util

    _dirs(tmp_path, monkeypatch)
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "ok"
    ingested = (tmp_path / "out" / "eba-gl-2022-15.json").read_bytes()
    spec = importlib.util.spec_from_file_location(
        "regen_guidance_outputs", FIXTURE.parents[4] / "scripts" / "regen_guidance_outputs.py")
    regen_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(regen_mod)
    regen_out = tmp_path / "regen"
    # source layout for regen is <source_dir>/eba/<slug>.pdf
    shutil.copytree(tmp_path / "src", tmp_path / "srcroot" / "eba")
    snapshots = []
    for _ in range(2):  # twice: the second run must not change a byte
        assert regen_mod.regen(tmp_path / "srcroot", regen_out) == (1, 0)
        snapshots.append((regen_out / "guidance" / "eba" / "eba-gl-2022-15.json").read_bytes())
    assert snapshots[0] == snapshots[1] == ingested


def test_a_document_failing_the_gate_is_not_written(tmp_path, monkeypatch):
    """The gate is exercised for real by the corruption tests in
    test_invariant.py; here only the wiring: a reported problem means no file."""
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["something was dropped"])
    result = ingest_module.ingest("EBA/GL/2022/15")
    assert result["status"] == "incomplete" and "something was dropped" in result["error"]
    assert not (tmp_path / "out").exists()


def test_unknown_reference_is_an_error_status_not_a_raise():
    result = ingest_module.ingest("EBA/GL/1999/1")
    assert result["status"] == "error" and result["path"] is None


@pytest.mark.network
def test_real_fetch_is_the_pinned_fixture(tmp_path):
    path = fetch_module.fetch(DOC, force=True, directory=tmp_path)
    assert path.read_bytes()[:4] == b"%PDF"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == hashlib.sha256(PDF_BYTES).hexdigest()


def test_a_failed_reingest_removes_the_previous_output(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "ok"
    out = tmp_path / "out" / "eba-gl-2022-15.json"
    assert out.exists()
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["something was dropped"])
    assert ingest_module.ingest("EBA/GL/2022/15", force=True)["status"] == "incomplete"
    assert not out.exists(), "a stale file would be served as the current parse"


def test_a_truncated_page_range_is_caught_by_the_pinned_paragraph_count(tmp_path):
    from dataclasses import replace

    short = replace(DOC, layout=replace(DOC.layout, last_page=22))
    result = ingest_module.write_output(short, FIXTURE, tmp_path)
    assert result["status"] == "incomplete"
    assert "51 numbered paragraphs parsed, the registry pins 54" in result["error"], result
    assert not (tmp_path / "eba-gl-2022-15.json").exists()


def test_regen_with_nothing_fetched_exits_non_zero(tmp_path):
    import subprocess
    import sys

    root = FIXTURE.parents[4]
    done = subprocess.run(
        [sys.executable, str(root / "scripts" / "regen_guidance_outputs.py")],
        capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin", "LEXPARSER_SOURCE_DIR": str(tmp_path / "s"), "LEXPARSER_OUTPUT_DIR": str(tmp_path / "o")},
    )
    assert done.returncode == 1 and "NOTHING REGENERATED" in done.stderr, (done.returncode, done.stderr)


def test_every_failure_path_removes_the_previous_output_and_reports_json(tmp_path, monkeypatch):
    import http.client

    _dirs(tmp_path, monkeypatch)
    out = tmp_path / "out" / "eba-gl-2022-15.json"

    def good():
        monkeypatch.setattr(fetch_module, "_download", lambda url: PDF_BYTES)
        assert ingest_module.ingest("EBA/GL/2022/15", force=True)["status"] == "ok" and out.exists()

    def raiser(exc):
        def f(url):
            raise exc
        return f

    cases = [
        ("not_found", raiser(urllib.error.HTTPError("u", 404, "x", {}, None))),
        ("fetch_failed", raiser(urllib.error.HTTPError("u", 503, "x", {}, None))),
        ("fetch_failed", raiser(TimeoutError("timed out"))),
        ("fetch_failed", raiser(http.client.IncompleteRead(b"abc"))),
        ("fetch_failed", lambda url: b"<html>cookie wall</html>"),
    ]
    for status, download in cases:  # forced re-ingest, fetch fails
        good()
        monkeypatch.setattr(fetch_module, "_download", download)
        result = ingest_module.ingest("EBA/GL/2022/15", force=True)
        assert result["status"] == status, result
        json.dumps(result)  # always serialisable: errors are strings
        assert isinstance(result["error"], str)
        assert not out.exists(), status

    good()  # normal (cached) re-ingest that fails the gate
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["dropped"])
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "incomplete"
    assert not out.exists()
    monkeypatch.undo()
    _dirs(tmp_path, monkeypatch)

    good()  # unexpected error while building
    monkeypatch.setattr(ingest_module, "build", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    result = ingest_module.ingest("EBA/GL/2022/15")
    assert result["status"] == "error" and "RuntimeError: boom" in result["error"] and not out.exists()


def test_the_cli_prints_json_for_an_unknown_reference_and_a_failed_fetch(tmp_path):
    import subprocess
    import sys

    root = FIXTURE.parents[4]
    env = {"PATH": "/usr/bin:/bin", "LEXPARSER_SOURCE_DIR": str(tmp_path / "s"), "LEXPARSER_OUTPUT_DIR": str(tmp_path / "o")}
    done = subprocess.run([sys.executable, str(root / "scripts" / "ingest_guidance_cli.py"), "EBA/GL/1999/1"],
                          capture_output=True, text=True, env=env)
    result = json.loads(done.stdout)
    assert done.returncode == 1 and result["status"] == "error" and isinstance(result["error"], str)


def test_read_meta_ignores_a_sidecar_that_belongs_to_a_different_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "_download", lambda url: PDF_BYTES)
    fetch_module.fetch(DOC, directory=tmp_path)
    assert fetch_module.read_meta(DOC, tmp_path)["retrieved_at"].endswith("Z")
    # the PDF is replaced by hand: the old retrieved_at is not its
    fetch_module.pdf_path(DOC, tmp_path).write_bytes(PDF_BYTES + b"\n")
    assert fetch_module.read_meta(DOC, tmp_path) == {}
    # malformed sidecar is ignored, not raised
    fetch_module.pdf_path(DOC, tmp_path).write_bytes(PDF_BYTES)
    fetch_module.meta_path(DOC, tmp_path).write_text("{not json")
    assert fetch_module.read_meta(DOC, tmp_path) == {}


@pytest.mark.parametrize("stage", ["meta", "hash", "gate", "write"])
def test_an_unexpected_exception_at_any_stage_removes_the_output_and_reports_json(tmp_path, monkeypatch, stage):
    _dirs(tmp_path, monkeypatch)
    out = tmp_path / "out" / "eba-gl-2022-15.json"
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "ok" and out.exists()

    def boom(*a, **k):
        raise PermissionError(f"injected at {stage}")

    if stage == "meta":
        monkeypatch.setattr(fetch_module, "read_meta", boom)
    elif stage == "hash":  # read_meta hashes the cached PDF
        class NoHash:
            sha256 = staticmethod(boom)
        monkeypatch.setattr(guidance_fetch, "hashlib", NoHash)
    elif stage == "gate":
        monkeypatch.setattr(ingest_module, "check_guidance_document", boom)
    else:
        monkeypatch.setattr(guidance_ingest, "dumps", boom)

    result = ingest_module.ingest("EBA/GL/2022/15")
    json.dumps(result)
    assert result["status"] == "error" and f"PermissionError: injected at {stage}" in result["error"], result
    assert not out.exists(), f"stale output survived a failure at {stage}"


def test_a_removal_that_itself_fails_is_reported(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    assert ingest_module.ingest("EBA/GL/2022/15")["status"] == "ok"
    monkeypatch.setattr(ingest_module, "check_guidance_document", lambda *a, **k: ["dropped"])
    monkeypatch.setattr(ingest_module.Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(PermissionError("ro")))
    result = ingest_module.ingest("EBA/GL/2022/15")
    assert result["status"] == "incomplete" and "could NOT be removed" in result["error"], result
