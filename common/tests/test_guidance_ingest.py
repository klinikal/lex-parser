"""The guidance flow's failure policy (shared by EBA, ESMA, FCA and JMLSG): a failed download or a failed gate keeps
the previously served file and says so, and the parse that failed the gate goes to `_failed/`."""

import json
from types import SimpleNamespace

import pytest

from common import atomic, guidance_ingest

SERVED = b'{"old": true}\n'
DOC = SimpleNamespace(slug="x-1", scheme=None, numbered_paragraphs=1)


class FetchFailed(Exception):
    pass


class FetchNotFound(Exception):
    pass


def _fetch_module(error=None):
    def fetch(doc, force=False):
        if error:
            raise error
        return "cached.pdf"

    return SimpleNamespace(fetch=fetch, read_meta=lambda doc: {"retrieved_at": "t"},
                           FetchFailed=FetchFailed, FetchNotFound=FetchNotFound)


def _ingest(out_dir, fetch_module, problems=()):
    def write_output(doc, pdf, out_dir, retrieved_at):
        return guidance_ingest.write_output(
            doc, pdf, out_dir, retrieved_at, build=lambda *a: ({"document": {"id": "x"}, "n": "é"}, "body"),
            check=lambda *a: list(problems), layout=None)

    return guidance_ingest.ingest("x", True, resolve=lambda ref: DOC, unresolvable=KeyError, fetch_module=fetch_module,
                                  write_output=write_output, out_dir=out_dir)


def _with_served(tmp_path):
    (tmp_path / "x-1.json").write_bytes(SERVED)
    return tmp_path


@pytest.mark.parametrize("error,status", [(FetchFailed("network down"), "fetch_failed"),
                                          (FetchNotFound("gone"), "not_found"),
                                          (RuntimeError("boom"), "error")])
def test_a_failed_download_keeps_the_served_file(tmp_path, error, status):
    out = _with_served(tmp_path)
    result = _ingest(out, _fetch_module(error))
    assert result["status"] == status and result["kept_existing"] is True and "kept_existing_modified" in result
    assert (out / "x-1.json").read_bytes() == SERVED
    json.dumps(result)


def test_a_failed_gate_keeps_the_served_file_and_writes_the_parse_to_failed(tmp_path):
    out = _with_served(tmp_path)
    result = _ingest(out, _fetch_module(), problems=["dropped a paragraph"])
    assert result["status"] == "incomplete" and "dropped a paragraph" in result["error"]
    assert result["kept_existing"] is True
    assert (out / "x-1.json").read_bytes() == SERVED
    failed = (out / "_failed" / "x-1.json").read_bytes()
    assert failed.endswith(b"}\n") and "é".encode() in failed


def test_a_first_ingest_that_fails_serves_nothing_and_says_so(tmp_path):
    result = _ingest(tmp_path, _fetch_module(), problems=["dropped"])
    assert result["kept_existing"] is False and not (tmp_path / "x-1.json").exists()
    assert (tmp_path / "_failed" / "x-1.json").exists()


def test_a_clean_ingest_replaces_the_served_file_with_a_trailing_newline_and_clears_failed(tmp_path):
    out = _with_served(tmp_path)
    _ingest(out, _fetch_module(), problems=["dropped"])
    result = _ingest(out, _fetch_module())
    assert result["status"] == "ok" and "kept_existing" not in result
    text = (out / "x-1.json").read_text(encoding="utf-8")
    assert text == json.dumps({"document": {"id": "x"}, "n": "é"}, indent=2, ensure_ascii=False) + "\n"
    assert not (out / "_failed" / "x-1.json").exists()


def test_an_exception_while_writing_keeps_the_served_file(tmp_path, monkeypatch):
    out = _with_served(tmp_path)
    monkeypatch.setattr(atomic, "write_json_atomic", lambda *a, **k: (_ for _ in ()).throw(PermissionError("ro")))
    result = _ingest(out, _fetch_module())
    assert result["status"] == "error" and "PermissionError" in result["error"] and result["kept_existing"] is True
    assert (out / "x-1.json").read_bytes() == SERVED
