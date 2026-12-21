"""get() and list_sources() — the read path."""

from pathlib import Path

import pytest

from common.paths import OUTPUT_DIR
from conftest import require_output_json
from gateway import verbs
from gateway.adapters import guidance


def _require_cobs4():
    if not (OUTPUT_DIR / "fca" / "cobs" / "cobs4.json").exists():
        pytest.skip("output/fca/cobs/cobs4.json not cached")


ENVELOPE_KEYS = {"status", "source", "provisions", "document", "result", "error", "hint"}


def test_all_three_sources_return_the_same_envelope_shape():
    # Success criterion S1: one shape, source auto-detected, no source= given.
    for ref in ("Regulation (EU) 2023/1114", "uksi/2017/752", "COBS 4.12A.1"):
        assert set(verbs.get(ref)) == ENVELOPE_KEYS


def test_get_auto_detects_the_source():
    assert verbs.get("uksi/2017/752")["source"] == "uk"
    assert verbs.get("COBS 4.12A.1")["source"] == "fca"


def test_unmatched_reference_is_not_found_and_does_not_raise():
    result = verbs.get("what is the meaning of life")
    assert result["status"] == "not_found"
    assert result["error"]


def test_unknown_explicit_source_is_an_error():
    result = verbs.get("anything", source="sweden")
    assert result["status"] == "error"
    assert "sweden" in result["error"]


def test_uncached_document_returns_not_cached_with_an_ingest_hint():
    # Success criterion S3. Regulation (EU) 2019/2088 (SFDR) is a real
    # regulation that resolves cleanly but is not in the cached corpus.
    result = verbs.get("Regulation (EU) 2019/2088")
    assert result["status"] == "not_cached"
    assert result["hint"]
    assert "ingest" in result["hint"]
    assert "2019/2088" in result["hint"]


def test_a_large_document_is_gated_not_silently_truncated():
    # A quiet half-answer is the failure mode this project exists to avoid.
    require_output_json("mica")
    result = verbs.get("mica")
    assert result["status"] == "too_large"
    assert result["provisions"] == []
    assert result["result"]["total"] > 1000
    assert "limit=0" in result["hint"]


def test_limit_zero_is_the_explicit_override():
    require_output_json("mica")
    result = verbs.get("mica", limit=0)
    assert result["status"] == "ok"
    assert len(result["provisions"]) > 1000
    assert result["result"]["returned"] == result["result"]["total"]


def test_limit_and_offset_page_through():
    require_output_json("mica")
    first = verbs.get("mica", limit=5)
    second = verbs.get("mica", limit=5, offset=5)
    assert first["status"] == "ok"
    assert len(first["provisions"]) == 5
    assert first["result"]["total"] > 1000  # the true total, not the page size
    assert first["provisions"][0]["id"] != second["provisions"][0]["id"]


def test_a_small_result_is_not_gated():
    _require_cobs4()
    result = verbs.get("COBS 4.1.1")
    assert result["status"] == "ok"
    assert result["provisions"]


def test_the_gate_applies_to_document_granularity_too():
    # The tree is larger than the provision list, not smaller.
    require_output_json("mica")
    assert verbs.get("mica", granularity="document")["status"] == "too_large"


def test_document_granularity_populates_the_rich_tree():
    require_output_json("mica")
    result = verbs.get("mica", granularity="document", limit=0)
    assert result["status"] == "ok"
    assert "articles" in result["document"]


def test_fca_document_granularity_is_ok_with_a_null_tree():
    # Tier 2 is optional. A source without a tree is not an error.
    _require_cobs4()
    result = verbs.get("COBS 4.1.1", granularity="document")
    assert result["status"] == "ok"
    assert result["document"] is None
    assert result["provisions"]


def test_fca_reference_narrows_to_a_single_provision():
    _require_cobs4()
    result = verbs.get("COBS 4.1.1")
    assert result["status"] == "ok"
    assert [p["label"] for p in result["provisions"]] == ["COBS 4.1.1"]


def test_missing_provision_in_a_cached_chapter_is_not_found():
    _require_cobs4()
    result = verbs.get("COBS 4.999.999")
    assert result["status"] == "not_found"


def test_list_sources_reports_capabilities():
    # Success criterion S6.
    result = verbs.list_sources()
    assert result["status"] == "ok"
    sources = result["result"]["sources"]
    assert "define" not in sources["se"]["verbs"]
    assert "define" in sources["eu"]["verbs"]


def test_list_sources_reports_cached_document_counts():
    require_output_json("mica")
    sources = verbs.list_sources()["result"]["sources"]
    assert sources["eu"]["documents"] >= 1


def test_get_could_not_read_is_an_error_not_a_raise(monkeypatch):
    # Mirrors test_could_not_check_is_an_error_never_exists_false: an
    # adapter read failure must become an error envelope, not propagate.
    _require_cobs4()
    from gateway.adapters import fca

    def boom(_document_id):
        raise OSError("cache unreadable")

    monkeypatch.setattr(fca, "provisions", boom)
    result = verbs.get("COBS 4.1.1")
    assert result["status"] == "error"
    assert "OSError" in result["error"]


def test_list_sources_survives_an_adapter_documents_failure(monkeypatch):
    from gateway.adapters import fca

    def boom():
        raise OSError("cache unreadable")

    monkeypatch.setattr(fca, "documents", boom)
    result = verbs.list_sources()
    assert result["status"] == "ok"
    assert result["result"]["sources"]["fca"]["documents"] is None
    # other sources still reported
    assert "eu" in result["result"]["sources"]


@pytest.mark.parametrize("indexed", ["", "off"])
def test_a_bare_guidance_paragraph_number_names_the_p_id(indexed, monkeypatch):
    # #102: agents asked for provision="10.7" and only "p10.7" worked. All four spellings, on the
    # index and the JSON path, answer the same paragraph in get and validate; a number the
    # document lacks stays not_found and the hint names the forms.
    if not (OUTPUT_DIR / "guidance" / "fca" / "fca-fg17-6.json").exists():
        pytest.skip("FG17/6 not cached")
    monkeypatch.setenv("LEX_INDEX", indexed)
    for answer in (verbs.get("FG17/6 10.7"), verbs.get("FG17/6", provision="10.7"),
                   verbs.get("FG17/6", provision="p10.7"), verbs.get("FG17/6, paragraph 10.7"),
                   verbs.validate("FG17/6", provision="10.7")):
        assert answer["status"] == "ok"
        assert answer["provisions"][0]["id"] == "p10.7"
    same = verbs.validate("FG17/6 p10.7")
    assert same["status"] == "ok" and same["provisions"][0]["id"] == "p10.7"
    missing = verbs.get("FG17/6", provision="10.9999")
    assert missing["status"] == "not_found" and "p10.7" in missing["hint"]
    # validate never says ok with nothing behind it
    gone = verbs.validate("FG17/6", provision="10.9999")
    assert gone["status"] == "not_found" and gone["result"]["exists"] is False and not gone["provisions"]


@pytest.mark.parametrize("indexed", ["", "off"])
def test_a_bare_jmlsg_paragraph_number_validates(indexed, monkeypatch):
    if not (OUTPUT_DIR / "guidance" / "jmlsg" / "jmlsg-part-1.json").exists():
        pytest.skip("JMLSG Part I not cached")
    monkeypatch.setenv("LEX_INDEX", indexed)
    jm = verbs.validate("jmlsg-part-1", provision="6")
    assert jm["status"] == "ok" and jm["provisions"][0]["id"] == "p6"


@pytest.mark.parametrize("indexed", ["", "off"])
def test_a_number_that_is_also_an_annex_paragraph_is_ambiguous(indexed, monkeypatch):
    """Never a silent pick: main-text p1 and Annex I p1 both exist."""
    # EBA text is freely reusable: a two-paragraph excerpt (main p1 and Annex I p1) stands in for the cached document.
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", Path(__file__).parent / "fixtures" / "guidance")
    monkeypatch.setenv("LEX_INDEX", indexed)
    for call in (verbs.get, verbs.validate):
        clash = call("eba-gl-2021-05", provision="1")
        assert clash["status"] == "ambiguous" and "p1" in clash["result"]["candidates"]
        assert any(c.endswith(".p1") for c in clash["result"]["candidates"])
