"""`define` finds a defined term through a variant, a short or long form or a typo, and says so (#93). Real data."""

import pytest

from gateway import verbs
from gateway.adapters import eu, uk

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
def test_define_forgives_the_term(asked, term, reason):
    if "32009L0110" not in eu.documents() or "uksi/2011/99" not in uk.documents():
        pytest.skip("EMD2 (eu 32009L0110) or the EMRs (uk uksi/2011/99) not cached: output/ is empty")
    answer = verbs.define(asked, jurisdiction=["eu", "uk"])
    held = {(d["source"], d["document_id"]) for d in answer["result"]["definitions"]}
    assert answer["status"] == "ok" and {d["term"] for d in answer["result"]["definitions"]} == {term}
    assert {("eu", "32009L0110"), ("uk", "uksi/2011/99")} <= held
    assert [m["reason"] for m in answer["result"].get("matched", [])] == ([reason] if reason else [])


def test_define_no_match_says_why():
    answer = verbs.define("zzqxj", jurisdiction="eu")
    assert answer["status"] == "not_found" and answer["result"]["reason"] == "no_term_match" and answer["hint"]


def _need_data():
    if "32009L0110" not in eu.documents() or "uksi/2011/99" not in uk.documents():
        pytest.skip("EMD2 (eu 32009L0110) or the EMRs (uk uksi/2011/99) not cached: output/ is empty")


def test_define_typo_with_two_terms_is_ambiguous():
    _need_data()
    answer = verbs.define("authoried person")
    assert answer["status"] == "ambiguous" and answer["result"]["definitions"] == []
    assert {"uk", "ca"} <= {c["source"] for c in answer["result"]["candidates"]}


def test_define_exact_in_one_source_does_not_hide_the_long_form_in_another():
    _need_data()
    from gateway.adapters import fca
    if "glossary" not in fca.documents():
        pytest.skip("FCA Glossary not cached")
    answer = verbs.define("PSP")
    terms = {(d["source"], d["term"]) for d in answer["result"]["definitions"]}
    assert ("fca", "PSP") in terms and any(t == "payment service provider" and s != "fca" for s, t in terms)
    assert answer["result"]["definitions"][0]["term"] == "PSP"  # exact first
    assert [m["reason"] for m in answer["result"]["matched"]] == ["short_long_form"]


def test_search_auto_term_leg_answers_a_typo():
    _need_data()
    answer = verbs.search(["emonye"], mode="auto")
    assert answer["result"]["definitions"] and answer["result"]["matched"][0]["reason"] == "typo"


def test_fca_gap_text_agrees_with_what_is_held(monkeypatch, tmp_path):
    from gateway.adapters import fca
    (tmp_path / "cobs").mkdir()
    (tmp_path / "cobs" / "cobs4.json").write_text("{}")
    monkeypatch.setattr(fca, "FCA_CACHE_DIR", tmp_path)
    assert "only 1 chapter(s)" in fca.not_searched()[0]["detail"] and "1 cached chapter" in fca.scope_warning()
    (tmp_path / "glossary").mkdir()
    (tmp_path / "glossary" / "glossary.json").write_text("{}")  # the bulk loader wrote the Glossary: not a chapter
    assert "Technical Standards are not loaded" in fca.not_searched()[0]["detail"] and "1 chapters of 1" in fca.not_searched()[0]["detail"]
    assert "Technical Standards" in fca.scope_warning() and "only" not in fca.not_searched()[0]["detail"]
