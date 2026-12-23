"""A Handbook section or chapter is cited as the rules inside it; the API names rules only (real names, no data needed)."""

import json

import pytest

from gateway import verbs
from gateway.adapters import fca
from sources.fca import crawl

from conftest import only_adapters

CHAPTERS = {
    "bcobs2": ["BCOBS 2.1.1", "BCOBS 2.2.1", "BCOBS 2.2A.1", "BCOBS 2.3.1", "BCOBS 2.3.1A", "BCOBS 2.3.2",
               "BCOBS 2.3.10", "BCOBS 2 Annex 1"],
    "sysc8": ["SYSC 8.1.-2", "SYSC 8.1.1", "SYSC 8.1.6-A", "SYSC 8.1.10", "SYSC 8.10.1"],
    "prin3": ["PRIN 3.2.1A", "PRIN 3.2.2-A", "PRIN 3.3.1"],
    "prin2a": ["PRIN 2A.7.1", "PRIN 2A.7.2", "PRIN 2A.1.1"],
}


@pytest.fixture(params=["off", ""], ids=["json", "index"])
def held(monkeypatch, tmp_path, request):
    for chapter, names in CHAPTERS.items():
        folder = tmp_path / "fca" / chapter.rstrip("0123456789a")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{chapter}.json").write_text(json.dumps(
            {"chapter_id": chapter, "provision": [{"ProvisionName": n, "ProvisionType": "Rules", "Content": f"text of {n}"} for n in names]}))
    monkeypatch.setattr(fca, "FCA_CACHE_DIR", tmp_path / "fca")
    only_adapters(monkeypatch, "fca")
    monkeypatch.setattr(crawl, "FCA_CACHE_DIR", tmp_path / "fca")
    monkeypatch.setenv("LEXPARSER_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("LEX_INDEX_PATH", str(tmp_path / "index" / "lex.sqlite"))
    monkeypatch.setenv("LEX_INDEX_CHECK", "always")
    monkeypatch.setenv("LEX_INDEX", request.param)


def ids(answer):
    assert answer["status"] == "ok", answer
    return [p["id"] for p in answer["provisions"]]


def test_a_section_is_its_rules_in_order_and_never_a_longer_section(held):
    assert ids(verbs.get("BCOBS 2.3", source="fca")) == ["BCOBS 2.3.1", "BCOBS 2.3.1A", "BCOBS 2.3.2", "BCOBS 2.3.10"]
    assert ids(verbs.get("BCOBS 2.2", source="fca")) == ["BCOBS 2.2.1"]  # not 2.2A
    assert ids(verbs.get("SYSC 8.1", source="fca")) == ["SYSC 8.1.-2", "SYSC 8.1.1", "SYSC 8.1.6-A", "SYSC 8.1.10"]  # not 8.10
    assert ids(verbs.get("PRIN 2A.7", source="fca")) == ["PRIN 2A.7.1", "PRIN 2A.7.2"]


def test_a_chapter_is_all_its_rules_and_annexes_under_the_limit_rules(held):
    assert len(ids(verbs.get("BCOBS 2", source="fca"))) == 8
    assert ids(verbs.get("bcobs2", limit=1)) == ["BCOBS 2.1.1"]


def test_odd_rule_numbers_stay_exact_and_suffixes_are_unchanged(held):
    for ref in ("SYSC 8.1.-2", "PRIN 3.2.1A", "PRIN 3.2.2-A", "BCOBS 2.3.1R"):
        assert len(ids(verbs.get(ref, source="fca"))) == 1
    assert ids(verbs.get("PRIN 3.2.2-A", source="fca")) == ["PRIN 3.2.2-A"]


def test_a_missing_section_is_not_found_and_names_the_sections_held(held):
    for answer in (verbs.get("BCOBS 2.9", source="fca"), verbs.validate("BCOBS 2.9", source="fca")):
        assert answer["status"] == "not_found"
        assert "BCOBS 2.1, BCOBS 2.2, BCOBS 2.2A, BCOBS 2.3" in answer["hint"]


def test_validate_and_search_read_a_section_as_get_does(held):
    assert verbs.validate("BCOBS 2.3", source="fca")["result"]["exists"] is True
    assert verbs.validate("BCOBS 2.3", "text of BCOBS 2.3.2", source="fca")["result"]["quote_found"] is True
    assert verbs.validate("BCOBS 2.3", "text of BCOBS 2.2.1", source="fca")["result"]["quote_found"] is False
    found = verbs.search("SYSC 8.1", mode="auto", limit=50)
    assert found["result"]["answered_by"] == "citation" and len(found["provisions"]) == 4
