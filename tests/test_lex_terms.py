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
