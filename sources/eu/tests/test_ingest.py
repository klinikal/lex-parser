"""ingest.py orchestration tests - resolve and fetch are monkeypatched so
this never touches the network. The real end-to-end parse path is
exercised by monkeypatching fetch() to return the existing MiCA fixture."""

import json

import pytest

import sources.eu.ingest as ingest_module
from sources.eu.fetch import FetchBlocked, FetchNotFound
from sources.eu.ingest import ingest
from sources.eu.resolve import UnresolvableReference


MICA_CELEX = "32023R1114"
MICA_HTML = "source_documents/mica.html"


def _require_mica_fixture():
    from pathlib import Path

    if not Path(MICA_HTML).exists():
        pytest.skip(f"{MICA_HTML} not fetched - see README Quick start")


@pytest.fixture
def isolated_dirs(tmp_path, monkeypatch):
    ondemand_dir = tmp_path / "ondemand"
    monkeypatch.setattr(ingest_module, "ONDEMAND_DIR", ondemand_dir)
    monkeypatch.setattr(ingest_module, "CONVERSION_INDEX_PATH", tmp_path / "conversion-index.json")
    return ondemand_dir


def test_ingest_writes_json_and_reports_unreviewed(isolated_dirs, monkeypatch):
    _require_mica_fixture()
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: MICA_CELEX)
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: (MICA_HTML, "source_documents/mica.pdf"))

    result = ingest("anything - resolve is mocked")

    assert result["status"] == "ok"
    assert result["celex"] == MICA_CELEX
    assert result["qa_status"] == "unreviewed"  # no conversion-index.json present in isolated_dirs
    written = json.loads((isolated_dirs / f"{MICA_CELEX}.json").read_text())
    assert len(written["articles"]) == 149  # MiCA (Regulation (EU) 2023/1114) has 149 articles


def test_ingest_reports_full_qa_status_from_conversion_index(isolated_dirs, monkeypatch):
    _require_mica_fixture()
    index_path = ingest_module.CONVERSION_INDEX_PATH
    index_path.write_text(json.dumps({
        "base_regulations": [{"celex": MICA_CELEX, "qa_status": "full"}],
        "secondary_legislation": [],
    }))
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: MICA_CELEX)
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: (MICA_HTML, "source_documents/mica.pdf"))

    result = ingest("anything")

    assert result["qa_status"] == "full"


def test_ingest_is_idempotent_and_does_not_refetch(isolated_dirs, monkeypatch):
    _require_mica_fixture()
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: MICA_CELEX)
    call_count = {"n": 0}

    def counting_fetch(celex):
        call_count["n"] += 1
        return MICA_HTML, "source_documents/mica.pdf"

    monkeypatch.setattr(ingest_module, "fetch", counting_fetch)

    ingest("first call")
    ingest("second call")

    assert call_count["n"] == 1


def test_ingest_maps_unresolvable_reference_to_error_status(isolated_dirs, monkeypatch):
    def raise_unresolvable(ref):
        raise UnresolvableReference("nope")

    monkeypatch.setattr(ingest_module, "resolve", raise_unresolvable)

    result = ingest("garbage")

    assert result == {"status": "error", "celex": None, "qa_status": None, "path": None, "error": "nope"}


def test_ingest_maps_fetch_blocked_to_blocked_status(isolated_dirs, monkeypatch):
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "39999R0001")

    def raise_blocked(celex):
        raise FetchBlocked("waf did not resolve")

    monkeypatch.setattr(ingest_module, "fetch", raise_blocked)

    result = ingest("blocked case")

    assert result["status"] == "blocked"
    assert result["path"] is None
    assert result["qa_status"] is None


def test_ingest_maps_generic_fetch_exception_to_error_status(isolated_dirs, monkeypatch):
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "39999R0004")

    def raise_generic(celex):
        raise RuntimeError("chromium not found")

    monkeypatch.setattr(ingest_module, "fetch", raise_generic)

    result = ingest("generic fetch failure case")

    assert result == {
        "status": "error",
        "celex": "39999R0004",
        "document_id": "39999R0004",
        "qa_status": None,
        "path": None,
        "error": "RuntimeError: chromium not found",
    }


def test_ingest_maps_fetch_not_found_to_not_found_status(isolated_dirs, monkeypatch):
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "39999R0002")

    def raise_not_found(celex):
        raise FetchNotFound("no such celex")

    monkeypatch.setattr(ingest_module, "fetch", raise_not_found)

    result = ingest("not found case")

    assert result["status"] == "not_found"


def test_ingest_maps_parse_exception_to_error_status(isolated_dirs, monkeypatch, tmp_path):
    # to_json is deliberately lenient for HTML with no matching ELI structure
    # (returns empty lists, doesn't raise - see core.py) so a genuinely malformed
    # ELI element is needed here: a recital table with the wrong cell count,
    # which parse_recitals explicitly raises ValueError on.
    bad_html = tmp_path / "bad.html"
    bad_html.write_text(
        '<html><div class="eli-subdivision" id="rct_1">'
        "<table><tr><td>only one cell</td></tr></table></div></html>"
    )
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "39999R0003")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: (str(bad_html), str(tmp_path / "bad.pdf")))

    result = ingest("malformed document case")

    assert result["status"] == "error"
    assert result["path"] is None
    assert result["error"] is not None


def test_force_reparses_existing_output(isolated_dirs, monkeypatch, tmp_path):
    isolated_dirs.mkdir(parents=True)
    html = tmp_path / "h.html"
    html.write_text("<html><body></body></html>")
    existing = isolated_dirs / "32099R0001.json"
    existing.write_text('{"stale": true}')
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32099R0001")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: (html, "h.pdf"))
    monkeypatch.setattr(ingest_module, "to_json", lambda path: {"fresh": True})
    monkeypatch.setattr(ingest_module, "eu_source_check", lambda text, data: ([], {"words_compared": 0}))

    assert ingest("x")["status"] == "ok"
    assert json.loads(existing.read_text()) == {"stale": True}  # default: cached, untouched
    assert ingest("x", force=True)["status"] == "ok"
    assert json.loads(existing.read_text()) == {"fresh": True, "source_check": {"words_compared": 0}}


def test_a_failed_reparse_leaves_the_existing_output_untouched(isolated_dirs, monkeypatch, caplog):
    isolated_dirs.mkdir(parents=True)
    existing = isolated_dirs / "32099R0001.json"
    existing.write_text('{"good": true}')
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32099R0001")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: ("h.html", "h.pdf"))

    def broken(path):
        raise ValueError("unknown element")

    monkeypatch.setattr(ingest_module, "to_json", broken)
    result = ingest("x", force=True)
    assert result["status"] == "error" and "ValueError" in result["error"]
    assert json.loads(existing.read_text()) == {"good": True}
    assert [p.name for p in isolated_dirs.iterdir()] == ["32099R0001.json"]  # no temp file left
    assert any(r.exc_info and r.exc_info[0] is ValueError for r in caplog.records)  # the traceback is logged


def _slug_output(directory, slug, celex):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{slug}.json").write_text(json.dumps({"celex": celex, "articles": []}), encoding="utf-8")


def test_ingest_refreshes_the_friendly_slug_that_records_the_celex(isolated_dirs, monkeypatch):
    root = isolated_dirs.parent
    _slug_output(root, "psd2", "32015L2366")
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32015L2366")
    written = []
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: ("page.html", "page.pdf"))
    monkeypatch.setattr(ingest_module, "write_checked", lambda html, out_dir, slug: (
        written.append((out_dir, slug)) or out_dir / f"{slug}.json", {}, []))

    result = ingest("Directive (EU) 2015/2366", force=True)

    assert written == [(root, "psd2")]
    assert result["document_id"] == "psd2" and result["path"] == str(root / "psd2.json")
    assert not (isolated_dirs / "32015L2366.json").exists()


def test_ingest_without_force_returns_the_existing_slug_and_writes_nothing(isolated_dirs, monkeypatch):
    root = isolated_dirs.parent
    _slug_output(root, "psd2", "32015L2366")
    before = (root / "psd2.json").read_bytes()
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32015L2366")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: pytest.fail("must not fetch"))
    monkeypatch.setattr(ingest_module, "write_checked", lambda *a: pytest.fail("must not write"))
    result = ingest("x")
    assert result["status"] == "ok" and result["document_id"] == "psd2" and result["path"] == str(root / "psd2.json")
    assert (root / "psd2.json").read_bytes() == before
    assert not isolated_dirs.exists() or not list(isolated_dirs.glob("*.json"))


def test_a_refresh_failing_the_gate_leaves_the_slug_untouched(isolated_dirs, monkeypatch):
    root = isolated_dirs.parent
    _slug_output(root, "psd2", "32015L2366")
    before = (root / "psd2.json").read_bytes()
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32015L2366")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: ("page.html", "page.pdf"))
    monkeypatch.setattr(ingest_module, "parse_checked",
                        lambda html: ({"celex": "32015L2366", "articles": [{"id": "new"}]}, ["words missing"]))
    result = ingest("x", force=True)
    assert result["status"] == "gate_failed" and result["document_id"] == "psd2"
    assert result["kept_existing"] is True
    assert (root / "psd2.json").read_bytes() == before
    assert (root / "_failed" / "psd2.json").exists()
    assert not isolated_dirs.exists() or not list(isolated_dirs.glob("*.json"))


def test_a_secondary_copy_is_refreshed_in_place_not_twinned_in_ondemand(isolated_dirs, monkeypatch):
    secondary = isolated_dirs.parent / "secondary"
    _slug_output(secondary, "32099L0001", "32099L0001")
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32099L0001")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: ("page.html", "page.pdf"))
    written = []
    monkeypatch.setattr(ingest_module, "write_checked", lambda html, out_dir, slug: (
        written.append((out_dir, slug)) or out_dir / f"{slug}.json", {}, []))
    result = ingest("x", force=True)
    assert written == [(secondary, "32099L0001")] and result["document_id"] == "32099L0001"
    assert not isolated_dirs.exists() or not list(isolated_dirs.glob("*.json"))


def test_ingest_of_an_act_held_under_no_slug_still_goes_to_ondemand(isolated_dirs, monkeypatch):
    _slug_output(isolated_dirs.parent, "other", "32099L0001")
    monkeypatch.setattr(ingest_module, "resolve", lambda ref: "32015L2366")
    monkeypatch.setattr(ingest_module, "fetch", lambda celex: ("page.html", "page.pdf"))
    monkeypatch.setattr(ingest_module, "write_checked", lambda html, out_dir, slug: (out_dir / f"{slug}.json", {}, []))
    result = ingest("x")
    assert result["document_id"] == "32015L2366"
