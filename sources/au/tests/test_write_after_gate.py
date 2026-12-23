"""An Australian parse that fails its gate is not served (it goes to _failed/); a stale "latest" is looked up again."""

import io
import json
import zipfile
from datetime import date, timedelta

import pytest

from sources.au import fetch as fetch_module
from sources.au import ingest as ingest_module

TITLE = "C2004A00818"


def _docx():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w/>")
    return buffer.getvalue()


def _meta(fetched_at):
    meta = {"version": {"docx": "C2026C00553.r0.v1", "docx_volumes": None}, "title": {}, "requested_date": None}
    if fetched_at:
        meta["fetched_at"] = fetched_at
    return meta


@pytest.fixture
def au(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_module, "AU_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest_module, "AU_OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(ingest_module, "FAILED_DIR", tmp_path / "out" / "_failed")
    (tmp_path / "src").mkdir()
    return tmp_path


def test_failing_gate_does_not_replace_a_good_file(au, monkeypatch):
    docx = au / "src" / "C2026C00553.r0.v1.docx"
    docx.write_bytes(_docx())
    monkeypatch.setattr(ingest_module.au_volumes, "load", lambda paths: ("doc", "vols", None))
    monkeypatch.setattr(ingest_module, "to_json", lambda paths, meta, loaded: {"v": 1})
    monkeypatch.setattr(ingest_module, "check_au_document", lambda doc, data, vols: [])
    assert ingest_module.ingest_files(TITLE, docx, _meta(None))["status"] == "ok"
    served = au / "out" / f"{TITLE}.json"
    before = served.read_bytes()

    monkeypatch.setattr(ingest_module, "to_json", lambda paths, meta, loaded: {"v": 2})
    monkeypatch.setattr(ingest_module, "check_au_document", lambda doc, data, vols: ["a unit was dropped"])
    result = ingest_module.ingest_files(TITLE, docx, _meta(None))
    assert result["status"] == "gate_failed"
    assert served.read_bytes() == before
    assert json.loads((au / "out" / "_failed" / f"{TITLE}.json").read_text()) == {"v": 2}
    assert [p.name for p in (au / "out").glob("*.json")] == [f"{TITLE}.json"]


def test_freshness_helpers():
    today = date(2026, 12, 23)
    assert ingest_module.age_days({"fetched_at": "2026-12-20"}, today) == 3
    assert ingest_module.age_days({}, today) is None and ingest_module.age_days({"fetched_at": "x"}, today) is None
    assert ingest_module._fresh({"fetched_at": date.today().isoformat()})
    assert not ingest_module._fresh({"fetched_at": (date.today() - timedelta(days=ingest_module.STALE_DAYS + 1)).isoformat()})
    assert not ingest_module._fresh({})  # no recorded date: looked up again


def _write_cached(au, fetched_at):
    (au / "src" / f"{TITLE}.meta.json").write_text(json.dumps(_meta(fetched_at)))
    (au / "src" / "C2026C00553.r0.v1.docx").write_bytes(_docx())


def test_a_stale_latest_asks_the_register_again(au, monkeypatch):
    _write_cached(au, (date.today() - timedelta(days=30)).isoformat())
    asked = []

    def resolve(reference, date=None):
        asked.append(reference)
        raise fetch_module.AuApiError("register unreachable")

    monkeypatch.setattr(ingest_module.au_resolve, "resolve", resolve)
    result = ingest_module.ingest(TITLE)
    assert asked and result["status"] == "fetch_failed"


def test_a_recent_latest_is_reused_and_reports_its_age(au, monkeypatch):
    _write_cached(au, (date.today() - timedelta(days=2)).isoformat())
    monkeypatch.setattr(ingest_module.au_resolve, "resolve", lambda *a, **k: pytest.fail("fresh enough: no lookup"))
    monkeypatch.setattr(ingest_module, "ingest_files", lambda slug, paths, meta: {"status": "ok", "id": slug, "path": "p", "error": None})
    result = ingest_module.ingest(TITLE)
    assert result["age_days"] == 2 and "2 day" in result["hint"]


def test_a_cached_docx_that_fails_validation_is_reported_with_a_hint(au, monkeypatch):
    _write_cached(au, date.today().isoformat())
    (au / "src" / "C2026C00553.r0.v1.docx").write_bytes(_docx()[:-20])
    result = ingest_module.ingest(TITLE)
    assert result["status"] == "fetch_failed" and "re-fetch with force" in result["error"]


def test_a_truncated_download_is_never_cached(au, monkeypatch):
    monkeypatch.setattr(fetch_module, "_request", lambda url: (b"PK\x03\x04 cut", {}))
    with pytest.raises(fetch_module.AuBadPayload):
        fetch_module.fetch_files({"registerId": "C2026C00553"}, want_pdf=False)
    assert not list((au / "src").iterdir())
