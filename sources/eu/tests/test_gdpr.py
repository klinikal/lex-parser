"""Regression fixtures from the GDPR verify loop (Epic 6 — second generalisation
test of the parser). Unlike DORA, no parser bugs were found here — the parser
generalised with zero code changes. These lock in the structural checks that
confirmed it, hand-checked against the real PDF ground truth
(source_documents/gdpr.pdf / gdpr.txt) and raw HTML.
"""

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.core import load, parse_articles, parse_recitals

GDPR_HTML = "source_documents/gdpr.html"


@pytest.fixture(scope="module")
def articles():
    return {a.number: a for a in parse_articles(load(require_source_document(GDPR_HTML)))}


@pytest.fixture(scope="module")
def recitals():
    return {r.number: r for r in parse_recitals(load(require_source_document(GDPR_HTML)))}


def test_article_4_definitions_numeric_keys(articles):
    """Art 4 ('Definitions') has 26 numbered items ('1.'-'26.'), the same
    quoted-key format used elsewhere for numeric lists — confirms the
    numeric-key path generalises to a genuinely large (26-item) real list,
    not just MiCA/DORA's smaller ones.
    """
    art_4 = articles["4"]
    assert len(art_4.paragraphs) == 1
    points = art_4.paragraphs[0].points
    assert [p.key for p in points] == [str(i) for i in range(1, 27)]
    assert points[0].text.startswith("‘personal data’ means")


def test_article_94_repeal_article_no_quoted_div_collision(articles):
    """Art 94 ('Repeal of Directive 95/46/EC') and the surrounding
    relationship-with-other-instruments articles (95, 98) reference other
    legal instruments but, unlike DORA's amendment articles, don't quote
    replacement text from them — confirmed no paragraph-id collision or
    dropped quoted-div content here (the two bug classes found in DORA).
    """
    art_94 = articles["94"]
    assert len(art_94.paragraphs) == 2
    assert art_94.paragraphs[0].text == (
        "Directive 95/46/EC is repealed with effect from 25 May 2018."
    )


def test_recital_127_one_stop_shop_not_truncated(recitals):
    """QA fan-out flagged this recital's PDF ground-truth text as looking
    short — checked directly and it's fully present in both gdpr.txt (with
    a kerning-split "one-stop-sh op") and the parsed JSON; false alarm, not
    a parser bug.
    """
    assert recitals[127].text.startswith(
        "Each supervisory authority not acting as the lead supervisory authority"
    )
    assert "one-stop-shop mechanism" in recitals[127].text


def test_article_53_top_level_dash_bullets_get_unique_ids(articles):
    """Found via the generic-invariants test suite (2026): Art 53(1) has 4
    dash-bulleted items ("—") directly under the paragraph, with no letter/
    number at all — unlike every other dash-bullet case seen so far (always
    nested under a lettered/numbered parent). parse_points's top-level call
    didn't pass a running dash_index, so all 4 defaulted to "bullet_0" and
    collided. Fixed by indexing top-level points the same way sub_points
    already were.
    """
    para_1 = articles["53"].paragraphs[0]
    ids = [p.id for p in para_1.points]
    assert len(ids) == len(set(ids)), f"duplicate point ids: {ids}"
    assert [p.key for p in para_1.points] == ["bullet_1", "bullet_2", "bullet_3", "bullet_4"]
    assert para_1.points[2].text == "their head of State; or"
