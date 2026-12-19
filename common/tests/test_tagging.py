"""Stemmer and stem-index behaviour of common/tagging.py (issue 11, item 4)."""

import pytest

from common.schema import Definition
from common.tagging import _build_stem_index, _find_usages, _stem


@pytest.mark.parametrize(
    "singular, plural",
    [
        ("service", "services"),
        ("licence", "licences"),
        ("notice", "notices"),
        ("license", "licenses"),
        ("fund", "funds"),
        ("policy", "policies"),
        ("address", "addresses"),
        ("branch", "branches"),
        ("box", "boxes"),
        ("fee", "fees"),
    ],
)
def test_singular_and_plural_share_a_stem(singular, plural):
    assert _stem(singular) == _stem(plural)


def test_non_plural_stems_unchanged_by_plural_handling():
    assert _stem("business") == "business"
    assert _stem("ass") == "ass"


@pytest.mark.parametrize(
    "a, b",
    [("note", "not"), ("rate", "rat"), ("here", "her"), ("more", "mor"), ("were", "wer")],
)
def test_no_new_conflations(a, b):
    assert _stem(a) != _stem(b)


# Expected values are what origin/main's _stem returns: none of these ends in
# "s" (bar the sibilant/ss cases), so plural handling must not change them.
_UNCHANGED = {
    "note": "note", "rate": "rate", "date": "date", "state": "state",
    "here": "here", "where": "where", "were": "were", "more": "more",
    "article": "article", "measure": "measure", "base": "base",
    "close": "close", "rule": "rule", "type": "type", "use": "use",
    "case": "case", "time": "time", "the": "the", "issue": "issue",
    "trade": "trade", "service": "service", "licence": "licence",
    "notice": "notice", "license": "license", "fee": "fee", "fund": "fund",
    "address": "address", "branch": "branch", "box": "box",
    "business": "business", "pass": "pass", "price": "price",
    "place": "place", "entity": "entity", "person": "person", "name": "name",
    "cause": "cause", "purpose": "purpose", "scope": "scope",
    "trading": "trad", "issued": "issu",
}


@pytest.mark.parametrize("word, expected", sorted(_UNCHANGED.items()))
def test_non_plural_words_stem_as_on_main(word, expected):
    assert _stem(word) == expected


def _d(term, cid, aliases=()):
    return Definition(term=term, aliases=list(aliases), text="x", citation_id=cid)


def test_plural_usage_matches_singular_definition():
    idx = _build_stem_index([_d("payment service", "001.point_1")])
    uses = _find_usages("Payment services are regulated", idx, None)
    assert [(u.term, u.citation_id) for u in uses] == [("payment service", "001.point_1")]


def test_same_stem_variants_yield_one_tag_citing_last_definition():
    # company/Company/companies share a stem tuple: one tag, last definition (as main).
    idx = _build_stem_index(
        [_d("company", "A.1"), _d("Company", "B.2"), _d("companies", "C.3")]
    )
    uses = _find_usages("the company and its companies", idx, None)
    assert [(u.term, u.citation_id) for u in uses] == [("companies", "C.3")]


def test_same_term_at_two_sites_yields_one_tag_citing_last_site():
    idx = _build_stem_index([_d("relevant person", "P1.s2"), _d("relevant person", "P3.s9")])
    uses = _find_usages("a relevant person", idx, None)
    assert [(u.term, u.citation_id) for u in uses] == [("relevant person", "P3.s9")]
    assert _find_usages("relevant person", idx, "P3.s9") == []


def test_alias_repeating_term_is_not_duplicated():
    idx = _build_stem_index([_d("licence", "A.1", aliases=["licences"])])
    assert len(_find_usages("a licence", idx, None)) == 1


def test_numbered_terms_each_tag_only_their_own_expression():
    idx = _build_stem_index(
        [
            _d("scope 1 DLT GHG emissions", "S1"),
            _d("scope 2 DLT GHG emissions", "S2"),
            _d("scope 3 DLT GHG emissions", "S3"),
        ]
    )
    text = "scope 1 DLT GHG emissions, scope 2 DLT GHG emissions and scope 3 DLT GHG emissions"
    uses = _find_usages(text, idx, None)
    assert [(u.term, u.citation_id) for u in uses] == [
        ("scope 1 DLT GHG emissions", "S1"),
        ("scope 2 DLT GHG emissions", "S2"),
        ("scope 3 DLT GHG emissions", "S3"),
    ]
    only2 = _find_usages("report scope 2 DLT GHG emissions", idx, None)
    assert [u.citation_id for u in only2] == ["S2"]


def test_a1_definition_does_not_tag_the_article_a():
    idx = _build_stem_index([_d("A1", "X.1")])
    assert _find_usages("a person under a duty of care", idx, None) == []
    assert [u.citation_id for u in _find_usages("amount A1 applies", idx, None)] == ["X.1"]


def test_digit_tokens_are_not_suffix_stripped():
    assert _stem("1990s") == "1990s"
    assert _stem("A1") == "a1"


def test_scoped_definition_tags_only_inside_its_scope():
    idx = _build_stem_index([_d("account", "R.d1")], scopes={"R.d1": ("reg-30-4",)})
    assert [u.term for u in _find_usages("an account", idx, None, "reg-30-4-a")] == ["account"]
    assert _find_usages("an account", idx, None, "reg-30-5") == []
    assert _find_usages("an account", idx, None, "reg-30-40") == []  # prefix needs the "-"


def test_scoped_definition_yields_to_nothing_outside_and_wide_one_elsewhere():
    idx = _build_stem_index(
        [_d("customer", "W.d1"), _d("customer", "S.d2")], scopes={"S.d2": ("reg-10-3-c",)}
    )
    assert [u.citation_id for u in _find_usages("a customer", idx, None, "reg-10-3-c")] == ["S.d2"]
    assert [u.citation_id for u in _find_usages("a customer", idx, None, "reg-11")] == ["W.d1"]


def test_idiom_and_proper_name_are_not_terms():
    idx = _build_stem_index([_d("account", "A.1"), _d("tribunal", "A.2"), _d("significant control", "A.3")])
    assert _find_usages("must take into account the risk", idx, None) == []
    assert _find_usages("appeal to the Upper Tribunal", idx, None) == []
    assert _find_usages("Persons with Significant Control", idx, None) == []
    assert [u.term for u in _find_usages("an account held", idx, None)] == ["account"]
