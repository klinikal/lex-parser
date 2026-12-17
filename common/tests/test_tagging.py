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


def test_other_stem_cases_unchanged():
    assert _stem("trading") == _stem("trade")
    assert _stem("issued") == _stem("issue")
    assert _stem("business") == "business"
    assert _stem("ass") == "ass"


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
