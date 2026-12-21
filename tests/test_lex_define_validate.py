"""define() and validate()."""

import json

import pytest

from common.paths import OUTPUT_DIR
from conftest import require_output_json
from gateway import verbs


def _require_cobs4():
    if not (OUTPUT_DIR / "fca" / "cobs" / "cobs4.json").exists():
        pytest.skip("output/fca/cobs/cobs4.json not cached")


def _require_mlr():
    if not (OUTPUT_DIR / "uk" / "uksi-2017-692.json").exists():
        pytest.skip("output/uk/uksi-2017-692.json not found — run scripts/regen_uk_outputs.py")


def test_define_finds_a_term_and_its_citation():
    require_output_json("mica")
    result = verbs.define("crypto-asset")
    assert result["status"] == "ok"
    entry = result["result"]["definitions"][0]
    assert entry["term"] == "crypto-asset"
    assert entry["citation_id"]
    assert entry["source"] == "eu"


def test_define_matches_an_alias():
    require_output_json("mica")
    terms = {d["term"] for d in verbs.define("DLT")["result"]["definitions"]}
    assert "distributed ledger technology" in terms


def test_define_against_a_source_without_a_glossary_is_unsupported_not_an_error():
    # Success criterion S4. Sweden has no glossary; that is a missing
    # capability, not a failure.
    result = verbs.define("client", source="se")
    assert result["status"] == "unsupported"
    assert result["error"] is None


def test_define_an_unknown_term_is_not_found():
    require_output_json("mica")
    assert verbs.define("zzzznotaterm")["status"] == "not_found"


def test_define_surfaces_every_uk_per_part_redefinition():
    # uk-query design decision: UK instruments legitimately redefine a
    # term per-Part with a genuinely different meaning
    # (parser_uk/definitions.py extracts one entry per distinct
    # definition SITE, not one per term) -- unlike the EU side's
    # single-glossary assumption. define() must surface every site, not
    # collapse to one. Real data: the Money Laundering Regulations 2017
    # redefine "beneficial owner" once per applicable Part.
    _require_mlr()
    result = verbs.define("beneficial owner", source="uk")
    assert result["status"] == "ok"
    entries = result["result"]["definitions"]
    assert len(entries) > 1
    assert all(entry["source"] == "uk" for entry in entries)
    citation_ids = {entry["citation_id"] for entry in entries}
    assert len(citation_ids) == len(entries)  # each site keeps its own distinct id


def test_validate_confirms_a_real_citation():
    _require_cobs4()
    result = verbs.validate("COBS 4.1.1")
    assert result["status"] == "ok"
    assert result["result"]["exists"] is True
    assert result["result"]["quote_found"] is None


def test_validate_reports_a_nonexistent_citation_as_absent():
    _require_cobs4()
    result = verbs.validate("COBS 4.999.999")
    assert result["status"] == "not_found"
    assert result["result"]["exists"] is False


def test_validate_accepts_a_genuine_quote():
    _require_cobs4()
    result = verbs.validate("COBS 4.1.1", quote="This chapter applies to a firm")
    assert result["result"]["quote_found"] is True


def test_validate_rejects_a_paraphrase():
    # Substring, not fuzzy — a paraphrase must fail.
    _require_cobs4()
    result = verbs.validate("COBS 4.1.1", quote="this bit is about companies broadly speaking")
    assert result["result"]["exists"] is True
    assert result["result"]["quote_found"] is False


def test_validate_normalises_whitespace_in_the_quote():
    _require_cobs4()
    result = verbs.validate("COBS 4.1.1", quote="This  chapter\n applies to a   firm")
    assert result["result"]["quote_found"] is True


def test_validate_works_on_legislation_too():
    require_output_json("mica")
    result = verbs.validate("mica")
    assert result["status"] == "ok"
    assert result["result"]["exists"] is True


def test_define_survives_one_adapters_documents_failure(monkeypatch):
    # A read failure scanning one adapter during a source=None define()
    # must not abort the whole call for every other adapter.
    require_output_json("mica")
    from gateway.adapters import eu

    def boom():
        raise OSError("cache unreadable")

    monkeypatch.setattr(eu, "documents", boom)
    result = verbs.define("crypto-asset")
    # "partial" when another source (the Irish AML Act) also defines the term.
    assert result["status"] in ("error", "partial")
    assert any(item["source"] == "eu" and "cache unreadable" in item["error"]
               for item in result["result"]["skipped"])


def test_could_not_check_is_an_error_never_exists_false(monkeypatch, tmp_path):
    # Success criterion S5. A read failure means "couldn't check", which is
    # NOT the same as "confirmed absent" — reporting exists:False here is
    # the exact bug sources/fca/lookup.py was corrected for.
    from gateway.adapters import fca

    def boom(_document_id):
        raise OSError("cache unreadable")

    monkeypatch.setattr(fca, "provisions", boom)
    result = verbs.validate("COBS 4.1.1")
    assert result["status"] == "error"
    assert result["result"] is None or result["result"].get("exists") is not False


def test_validate_garbled_input_is_not_found():
    result = verbs.validate("not a citation at all")
    assert result["status"] == "not_found"


def test_validate_reports_document_scope_when_no_provision_named():
    # An EU/UK reference names a document, not a provision. Saying so is
    # the difference between "MiCA contains this text somewhere" and
    # "Article 6(1) says this".
    require_output_json("mica")
    result = verbs.validate("mica", quote="crypto-asset white paper")
    assert result["result"]["scope"] == "document"


def test_validate_narrows_to_a_provision_when_one_is_named():
    require_output_json("mica")
    result = verbs.validate("mica", provision="006.001")
    assert result["result"]["scope"] == "provision"
    assert result["result"]["exists"] is True
    assert result["provisions"][0]["id"] == "006.001"


def test_validate_accepts_a_printed_label_as_well_as_an_id():
    require_output_json("mica")
    result = verbs.validate("mica", provision="Article 6(1)")
    assert result["result"]["exists"] is True
    assert result["provisions"][0]["id"] == "006.001"


def test_a_quote_from_the_wrong_article_no_longer_verifies():
    # THE bug this fix exists for: text genuinely in MiCA, but not in the
    # provision cited. Document-scope validation passed this.
    require_output_json("mica")
    elsewhere = verbs.get("mica", provision="001.001")["provisions"][0]["text"]
    result = verbs.validate("mica", provision="006.001", quote=elsewhere[:60])
    assert result["result"]["exists"] is True
    assert result["result"]["quote_found"] is False


def test_a_genuine_quote_from_the_cited_provision_still_verifies():
    require_output_json("mica")
    real = verbs.get("mica", provision="006.001")["provisions"][0]["text"]
    result = verbs.validate("mica", provision="006.001", quote=real[:60])
    assert result["result"]["quote_found"] is True


def test_an_unknown_provision_is_not_found_not_a_silent_document_check():
    require_output_json("mica")
    result = verbs.validate("mica", provision="999.999", quote="anything")
    assert result["result"]["exists"] is False
    assert result["result"]["scope"] == "provision"


def test_fca_citations_still_report_provision_scope():
    _require_cobs4()
    assert verbs.validate("COBS 4.1.1")["result"]["scope"] == "provision"
