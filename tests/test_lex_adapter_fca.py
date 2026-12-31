"""FCA adapter — real cached chapter under output/fca/."""

import pytest

from common.paths import OUTPUT_DIR
from gateway.adapters import fca


def _require_cobs4():
    if not (OUTPUT_DIR / "fca" / "cobs" / "cobs4.json").exists():
        pytest.skip("output/fca/cobs/cobs4.json not cached — run sources/fca/scripts/ingest.py")


def test_resolve_returns_both_chapter_and_provision_label():
    # The only source whose references are provision-level.
    assert fca.resolve("COBS 4.12A.1") == ("cobs4", "COBS 4.12A.1")


def test_resolve_normalises_case():
    assert fca.resolve("cobs 4.1.1") == ("cobs4", "COBS 4.1.1")


def test_resolve_claims_only_real_sourcebook_codes():
    # PSD2 / FSMA 2000 are letters-then-digits but not FCA sourcebooks: they must reach the EU / UK adapters.
    from gateway import registry, verbs

    for ref in ("PSD2", "FSMA 2000", "ZZZ 1.2.3"):
        assert fca.resolve(ref) is None
    assert (registry.detect("PSD2") or [None])[0] is not fca  # reaches eu when its directive is cached
    assert registry.detect("ZZZ 1.2.3") is None
    assert [fca.resolve(r)[0] for r in ("CASS 1.1.1", "CASSSCH 1", "CASSTP 1", "cobs 4.12A.1", "Cobs 4.1")] == [
        "cass1", "casssch1", "casstp1", "cobs4", "cobs4"]
    # an explicit source still reaches a sourcebook the list does not know
    assert registry.resolve_in(fca, "ZZZ 1.2.3") == ("zzz1", "ZZZ 1.2.3")
    assert verbs.get("ZZZ 1.2.3", source="fca")["status"] == "not_cached"


def test_documents_lists_cached_chapter_ids():
    _require_cobs4()
    assert "cobs4" in fca.documents()


def test_provisions_returns_none_for_an_uncached_chapter():
    assert fca.provisions("zz9") is None


def test_provisions_uses_provision_name_as_the_label():
    _require_cobs4()
    unit = next(u for u in fca.provisions("cobs4") if u["id"] == "COBS 4.1.1")
    assert unit["label"] == "COBS 4.1.1"


def test_provision_text_is_html_stripped():
    _require_cobs4()
    unit = next(u for u in fca.provisions("cobs4") if u["id"] == "COBS 4.1.1")
    assert "<div" not in unit["text"]
    assert "<a " not in unit["text"]
    assert "This chapter applies to a firm" in unit["text"]


def test_url_is_chapter_level_and_verified_shape():
    _require_cobs4()
    unit = next(u for u in fca.provisions("cobs4") if u["id"] == "COBS 4.1.1")
    assert unit["url"] == "https://www.handbook.fca.org.uk/handbook/COBS/4/"


def test_document_is_always_none_no_rich_tree_exists():
    _require_cobs4()
    assert fca.document("cobs4") is None


# ---- ingest: honours force, never downgrades a bulk-converted chapter, writes atomically (no live API: fake transport)

@pytest.fixture
def cache(monkeypatch, tmp_path):
    import json

    from sources.fca import crawl

    monkeypatch.setattr(fca, "FCA_CACHE_DIR", tmp_path / "fca")
    monkeypatch.setattr(crawl, "FCA_CACHE_DIR", tmp_path / "fca")
    calls = []

    def post_json(path, body, retries=3):
        calls.append(body["chapter_id"])
        return {"provision": [{"ProvisionName": "COBS 4.1.1", "Content": "live"}]}

    monkeypatch.setattr(crawl, "post_json", post_json)
    path = tmp_path / "fca" / "cobs" / "cobs4.json"
    path.parent.mkdir(parents=True)
    return path, calls, json


def test_ingest_of_a_cached_chapter_does_not_call_the_api_unless_forced(cache):
    path, calls, json = cache
    path.write_text(json.dumps({"chapter_id": "cobs4", "provision": [{"ProvisionName": "COBS 4.1.1"}], "_meta": {}}))
    answer = fca.ingest("COBS 4.1.1")
    assert answer["status"] == "ok" and answer["cached"] is True and calls == []
    assert fca.ingest("COBS 4.1.1", force=True)["status"] == "ok" and calls == ["cobs4"]
    assert json.loads(path.read_text())["provision"][0]["Content"] == "live"  # a plain chapter is refreshed


def test_ingest_never_replaces_a_bulk_converted_chapter_with_the_plain_shape(cache):
    path, calls, json = cache
    enriched = {"chapter_id": "cobs4", "provision": [{"ProvisionName": "COBS 4.1.1", "units": [{"id": "u"}]}],
                "_meta": {"converter_version": 1}}
    path.write_text(json.dumps(enriched))
    answer = fca.ingest("COBS 4.1.1", force=True)
    assert answer["status"] == "ok" and "bulk" in answer["note"]
    assert json.loads(path.read_text()) == enriched
    assert list(path.parent.glob("*.tmp")) == []


def test_ingest_reports_an_api_failure_as_a_status_not_an_exception(cache, monkeypatch):
    from sources.fca import crawl
    from sources.fca.fetch import FcaTransientError

    def stalled(path, body, retries=3):
        raise FcaTransientError("stalled")

    monkeypatch.setattr(crawl, "post_json", stalled)
    answer = fca.ingest("COBS 4.1.1")
    assert answer["status"] == "error" and "FcaTransientError" in answer["error"]


def test_cached_ingest_says_how_old_the_chapter_is_and_how_to_refresh(cache):
    path, calls, json = cache
    path.write_text(json.dumps({"chapter_id": "cobs4", "provision": [{"ProvisionName": "COBS 4.1.1"}],
                                "_meta": {"fetched_at": "2026-11-02T10:00:00+00:00"}}))
    answer = fca.ingest("COBS 4.1.1")
    assert answer["cached_as_of"] == "2026-11-02" and "force=True" in answer["note"] and calls == []


def test_a_provision_the_cached_chapter_lacks_says_the_cache_date_and_how_to_refresh(cache, monkeypatch, tmp_path):
    from gateway import verbs

    path, _calls, json = cache
    path.write_text(json.dumps({"chapter_id": "cobs4", "_meta": {"fetched_at": "2026-11-02T10:00:00+00:00"},
                                "provision": [{"ProvisionName": "COBS 4.1.1", "Content": "x"}]}))
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX", "off")
    answer = verbs.get("COBS 4.9.9", source="fca")
    assert answer["status"] == "not_found"
    assert "cached as of 2026-11-02" in answer["hint"] and "force=True" in answer["hint"]


def test_provision_carries_the_fcas_own_date_for_its_wording(tmp_path, monkeypatch):
    chapter = {"chapter_id": "disp1", "_meta": {"fetched_at": "2026-12-21"}, "provision": [
        {"ProvisionName": "DISP 1.10.1", "ProvisionType": "Rules", "ProvisionDate": "2022-07-29", "Content": "<p>x</p>"}]}
    monkeypatch.setattr(fca, "cached_chapter", lambda document_id: chapter)
    out = fca.provisions("disp1")
    assert out[0]["provision_date"] == "2022-07-29"


def test_provision_omits_the_date_key_when_the_source_has_none(monkeypatch):
    chapter = {"chapter_id": "disp1", "provision": [{"ProvisionName": "DISP 1.1.1", "ProvisionType": "Rules", "Content": "<p>x</p>"}]}
    monkeypatch.setattr(fca, "cached_chapter", lambda document_id: chapter)
    assert "provision_date" not in fca.provisions("disp1")[0]
