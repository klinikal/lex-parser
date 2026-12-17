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


def test_stem_collision_keeps_both_definitions():
    idx = _build_stem_index([_d("service", "A.1"), _d("services", "B.2")])
    uses = _find_usages("a service", idx, None)
    assert [(u.term, u.citation_id) for u in uses] == [("service", "A.1"), ("services", "B.2")]


def test_collision_self_exclusion_only_drops_own_definition():
    idx = _build_stem_index([_d("service", "A.1"), _d("services", "B.2")])
    uses = _find_usages("a service", idx, "A.1")
    assert [u.citation_id for u in uses] == ["B.2"]


def test_alias_repeating_term_is_not_duplicated():
    idx = _build_stem_index([_d("licence", "A.1", aliases=["licences"])])
    assert len(_find_usages("a licence", idx, None)) == 1
