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
    assert fca.provisions("prin1") is None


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
