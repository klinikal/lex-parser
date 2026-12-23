"""A title or abbreviation carried by more than one cached document is never answered with one of them (#92).

Built on small throwaway caches (a UK and an Irish Act of one title), so it runs without the real data."""

import json

import pytest

from gateway import registry, verbs
from gateway.adapters import eu, ie, uk

from conftest import only_adapters


def _act(title, text):
    paragraph = {"id": "section-1-1", "number": "1", "text": text, "label": "section 1(1)", "points": [], "trailing_text": "",
                 "terms_used": [], "amendments": [], "ordinal": 1}
    return {"document": {"title": title, "source_url": "http://example.test/x"}, "annexes": [], "definitions": [],
            "articles": [{"id": "section-1", "label": "section 1", "title": "Short title", "paragraphs": [paragraph],
                          "amendments": [], "ordinal": 1, "trailing_text": ""}]}


@pytest.fixture
def caches(monkeypatch, tmp_path):
    uk_dir, ie_dir = tmp_path / "uk", tmp_path / "ie"
    uk_dir.mkdir(), ie_dir.mkdir()
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", uk_dir)
    monkeypatch.setattr(ie, "IE_OUTPUT_DIR", ie_dir)
    monkeypatch.setenv("LEX_INDEX", "off")
    only_adapters(monkeypatch, "uk", "ie", "eu")
    (uk_dir / "ukpga-2018-12.json").write_text(json.dumps(_act("Data Protection Act 2018", "UK text.")))
    (ie_dir / "act-2018-7.json").write_text(json.dumps(_act("Data Protection Act 2018", "Irish text.")))
    (uk_dir / "uksi-2017-692.json").write_text(json.dumps(_act("The Money Laundering Regulations 2017", "MLR text.")))
    (uk_dir / "eur-2016-679.json").write_text(json.dumps(_act("UK GDPR", "UK GDPR text.")))
    return tmp_path


@pytest.mark.parametrize("name", ["Data Protection Act 2018", "DPA 2018"])
def test_a_shared_name_is_ambiguous_in_every_reference_path(caches, name):
    for envelope in (verbs.get(f"{name} section 1"), verbs.get(name), verbs.validate(name, quote="text"),
                     verbs.search(["text"], document=name), verbs.search([f"{name} section 1"], mode="auto", jurisdiction="all")):
        assert envelope["status"] == "ambiguous" and envelope["provisions"] == []
        found = {(c["source"], c["document_id"], c["jurisdiction"], c["year"]) for c in envelope["result"]["candidates"]}
        assert found == {("uk", "ukpga/2018/12", "United Kingdom", 2018), ("ie", "act/2018/7", "Ireland", 2018)}
        assert 'jurisdiction="uk"' in envelope["hint"] and 'jurisdiction="ie"' in envelope["hint"]


def test_jurisdiction_or_source_chooses_and_an_id_is_never_ambiguous(caches):
    assert verbs.get("Data Protection Act 2018 section 1", jurisdiction="uk")["provisions"][0]["text"] == "UK text."
    assert verbs.get("DPA 2018 s 1", source="ie")["provisions"][0]["text"] == "Irish text."
    assert verbs.get("act/2018/7 section 1")["provisions"][0]["text"] == "Irish text."
    assert verbs.validate("Data Protection Act 2018", quote="Irish text.", jurisdiction="ie")["status"] == "ok"
    auto = verbs.search(["DPA 2018 section 1"], mode="auto", jurisdiction="uk")
    assert auto["result"]["answered_by"] == "citation" and auto["provisions"][0]["document_id"] == "ukpga/2018/12"
    assert verbs.get("DPA 2018 section 1", jurisdiction="nowhere")["status"] == "error"


def test_common_names_resolve_and_an_unknown_one_still_fails(caches):
    assert verbs.get("MLRs 2017 section 1")["provisions"][0]["document_id"] == "uksi/2017/692"
    assert verbs.get("MLR 2017 section 1")["provisions"][0]["document_id"] == "uksi/2017/692"
    assert verbs.search(["MLRs section 1"], mode="auto", jurisdiction="uk")["result"]["answered_by"] == "citation"
    assert verbs.get("UK GDPR section 1")["provisions"][0]["document_id"] == "eur/2016/679"
    assert verbs.get("MLX 2017 section 1")["status"] == "not_found"
    unplaced = verbs.search(["MLX 2017 section 1"], mode="auto", jurisdiction="uk")
    assert unplaced["result"]["legs"][0]["unplaced"] == ["MLX 2017 section 1"] and "cites a provision" in unplaced["hint"]


def test_bare_gdpr_stays_the_eu_act(caches, monkeypatch, tmp_path):
    eu_dir = tmp_path / "eu"
    eu_dir.mkdir()
    monkeypatch.setattr(eu, "OUTPUT_DIR", eu_dir)
    monkeypatch.setattr(eu, "_ONDEMAND", eu_dir / "ondemand")
    (eu_dir / "gdpr.json").write_text(json.dumps(_act("General Data Protection Regulation", "EU text.")))
    assert registry.detect("GDPR")[:2] == (registry.ADAPTERS["eu"], "gdpr")


def test_sources_lists_the_aliases_of_cached_documents(caches):
    listed = verbs.list_sources()["result"]["sources"]["uk"]["aliases"]
    assert "MLRs" in listed["uksi/2017/692"] and "ukpga/2000/8" not in listed
