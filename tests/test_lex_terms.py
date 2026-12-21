"""`define` finds a defined term through a variant, a short or long form or a typo, and says so (#93).

Runs on a small throwaway cache (EMD2, the EMRs, a Canadian Act and an FCA Glossary entry), so it needs no real data."""

import json

import pytest

from gateway import verbs
from gateway.adapters import ca, eu, fca, uk
from sources.fca import crawl


def _defs(*terms):
    return {"document": {"title": "x"}, "articles": [], "annexes": [],
            "definitions": [{"term": t, "aliases": [], "text": f"\u201c{t}\u201d means a test definition.", "citation_id": f"term-{i}"}
                            for i, t in enumerate(terms)]}


@pytest.fixture
def world(monkeypatch, tmp_path):
    eu_dir, uk_dir, ca_dir, fca_dir = (tmp_path / n for n in ("eu", "uk", "ca", "fca"))
    for d in (eu_dir, uk_dir, ca_dir, fca_dir / "glossary"):
        d.mkdir(parents=True)
    monkeypatch.setattr(eu, "OUTPUT_DIR", eu_dir)
    monkeypatch.setattr(eu, "_ONDEMAND", eu_dir / "ondemand")
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", uk_dir)
    monkeypatch.setattr(ca, "CA_OUTPUT_DIR", ca_dir)
    monkeypatch.setattr(fca, "FCA_CACHE_DIR", fca_dir)
    monkeypatch.setattr(crawl, "FCA_CACHE_DIR", fca_dir)
    monkeypatch.setenv("LEX_INDEX", "off")
    emoney = ("electronic money", "electronic money institution")
    (eu_dir / "32009L0110.json").write_text(json.dumps(_defs(*emoney)))
    (uk_dir / "uksi-2011-99.json").write_text(json.dumps(_defs(*emoney, "payment service provider", "authorised person")))
    (ca_dir / "B-1.01.json").write_text(json.dumps(_defs("authorized person")))
    (fca_dir / "glossary" / "glossary.json").write_text(json.dumps(
        {"chapter_id": "glossary", "provision": [], "definitions": [
            {"term": "PSP", "aliases": [], "term_id": "G1", "citation_id": "G1", "text": "PSP means payment service provider."}]}))


CASES = [  # asked, term found, how it was read (None: held under exactly that term)
    ("electronic money", "electronic money", None),
    ("Electronic-Money", "electronic money", "variant"),
    ("e-money", "electronic money", "short_long_form"),
    ("emoney", "electronic money", "short_long_form"),
    ("EMI", "electronic money institution", "short_long_form"),
    ("e-money institution", "electronic money institution", "short_long_form"),
    ("emonye", "electronic money", "typo"),
    ("e-money instittion", "electronic money institution", "typo"),
]


@pytest.mark.parametrize("asked, term, reason", CASES)
def test_define_forgives_the_term(world, asked, term, reason):
    answer = verbs.define(asked, jurisdiction=["eu", "uk"])
    held = {(d["source"], d["document_id"]) for d in answer["result"]["definitions"]}
    assert answer["status"] == "ok" and {d["term"] for d in answer["result"]["definitions"]} == {term}
    assert {("eu", "32009L0110"), ("uk", "uksi/2011/99")} <= held
    assert [m["reason"] for m in answer["result"].get("matched", [])] == ([reason] if reason else [])


def test_define_no_match_says_why():
    answer = verbs.define("zzqxj", jurisdiction="eu")
    assert answer["status"] == "not_found" and answer["result"]["reason"] == "no_term_match" and answer["hint"]


def test_define_typo_with_two_terms_is_ambiguous(world):
    answer = verbs.define("authoried person")
    assert answer["status"] == "ambiguous" and answer["result"]["definitions"] == []
    assert {"uk", "ca"} <= {c["source"] for c in answer["result"]["candidates"]}


def test_define_exact_in_one_source_does_not_hide_the_long_form_in_another(world):
    answer = verbs.define("PSP")
    terms = {(d["source"], d["term"]) for d in answer["result"]["definitions"]}
    assert ("fca", "PSP") in terms and any(t == "payment service provider" and s != "fca" for s, t in terms)
    assert answer["result"]["definitions"][0]["term"] == "PSP"  # exact first
    assert [m["reason"] for m in answer["result"]["matched"]] == ["short_long_form"]


def test_search_auto_term_leg_answers_a_typo(world):
    answer = verbs.search(["emonye"], mode="auto")
    assert answer["result"]["definitions"] and answer["result"]["matched"][0]["reason"] == "typo"


def test_fca_gap_text_agrees_with_what_is_held(monkeypatch, tmp_path):
    (tmp_path / "cobs").mkdir()
    (tmp_path / "cobs" / "cobs4.json").write_text("{}")
    monkeypatch.setattr(fca, "FCA_CACHE_DIR", tmp_path)
    assert "only 1 chapter(s)" in fca.not_searched()[0]["detail"] and "1 cached chapter" in fca.scope_warning()
    (tmp_path / "glossary").mkdir()
    (tmp_path / "glossary" / "glossary.json").write_text("{}")  # the bulk loader wrote the Glossary: not a chapter
    assert "Technical Standards are not loaded" in fca.not_searched()[0]["detail"] and "1 chapters of 1" in fca.not_searched()[0]["detail"]
    assert "Technical Standards" in fca.scope_warning() and "only" not in fca.not_searched()[0]["detail"]
