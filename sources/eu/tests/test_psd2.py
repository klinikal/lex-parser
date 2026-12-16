"""Regression fixtures from the PSD2 verify loop (Directive (EU) 2015/2366,
32015L2366) — GitHub issue #2, found while verifying issue #1's ingest
entry point against the exact document it was filed about.
"""

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.annexes import parse_annexes
from sources.eu.core import load, parse_articles, parse_recitals

PSD2_HTML = "source_documents/psd2.html"


@pytest.fixture(scope="module")
def articles():
    return {a.number: a for a in parse_articles(load(require_source_document(PSD2_HTML)))}


@pytest.fixture(scope="module")
def annexes():
    return {a.id: a for a in parse_annexes(load(require_source_document(PSD2_HTML)))}


@pytest.fixture(scope="module")
def recitals():
    return {r.number: r for r in parse_recitals(load(require_source_document(PSD2_HTML)))}


def test_article_4_definitions_16_and_17(articles):
    """The exact case GitHub issue #1 was filed about: verbatim text of
    Art 4(16)/(17), needed by an external agent that could not get them
    before this repo had a callable ingest entry point.
    """
    para_1 = [p for p in articles["4"].paragraphs if p.number == "1"][0]
    points = {p.key: p for p in para_1.points}
    assert points["16"].text == (
        "‘account information service’ means an online service to provide "
        "consolidated information on one or more payment accounts held by "
        "the payment service user with either another payment service "
        "provider or with more than one payment service provider;"
    )
    assert points["17"].text == (
        "‘account servicing payment service provider’ means a payment "
        "service provider providing and maintaining a payment account for "
        "a payer;"
    )


def test_article_9_paragraph_1_blank_key_named_method_points(articles):
    """Art 9(1) uses the same 2-cell point-table shape as a real lettered
    point purely for visual indentation of named (not numbered) blocks —
    'Method A'/'Method B'/'Method C' — with a genuinely blank first cell (a
    lone non-breaking space, not a dash/letter/number). Confirmed via direct
    HTML inspection this is the only blank-key shape in the whole document
    (467 point-shaped tables checked, exactly 3 blank). Same "no printed
    label to lose" logic as the existing dash-bullet case: positional
    numbering is legitimate since there is nothing position-independent to
    preserve.
    """
    para_1 = [p for p in articles["9"].paragraphs if p.number == "1"][0]
    assert [pt.key for pt in para_1.points] == ["bullet_1", "bullet_2", "bullet_3"]
    assert para_1.points[0].text.startswith("Method A The payment institution")
    assert para_1.points[1].text.startswith("Method B The payment institution")
    assert para_1.points[2].text.startswith("Method C The payment institution")
    # Method B/C nest their own lettered/roman-numeral sub-points — this
    # existing nesting support generalises to a positionally-keyed parent,
    # not just a lettered/numbered one.
    method_b_points = {pt.key: pt for pt in para_1.points[1].sub_points}
    assert set(method_b_points) == {"a", "b", "c", "d", "e"}
    assert method_b_points["a"].text == "4,0 % of the slice of PV up to EUR 5 million; plus"


def test_article_110_quoted_paragraph_not_misattributed_to_wrong_article(articles):
    """Art 110 ('Amendments to Directive 2002/65/EC') quotes a single
    replacement paragraph — Art 4(5) of Directive 2002/65/EC — directly as
    its only body content, with no lettered list wrapping it (unlike DORA's
    amendment articles, which always wrap quoted text in a point table).
    The quoted div borrows the OTHER directive's own paragraph numbering
    (id="004.005"), which doesn't collide with any of PSD2's own divs, so it
    isn't caught by the existing recursive=False collision fix — it must be
    excluded from Art 110's own numbered-paragraph divs (since 004 != 110)
    and re-surface as an ordinary implicit (unnumbered-body) paragraph
    instead, with an id genuinely scoped to article 110.
    """
    art_110 = articles["110"]
    assert len(art_110.paragraphs) == 2
    assert art_110.paragraphs[0].id == "110.001"
    assert art_110.paragraphs[0].text == (
        "In Article 4 of Directive 2002/65/EC, paragraph 5 is replaced by the following:"
    )
    assert art_110.paragraphs[1].id == "110.002"
    assert art_110.paragraphs[1].text.startswith(
        "5. Where Directive (EU) 2015/2366 of the European Parliament and of the Council"
    )
    assert "shall be replaced with Articles 44, 45, 51 and 52" in art_110.paragraphs[1].text
    # No leading quote mark leaked into the parsed text.
    assert not art_110.paragraphs[1].text.startswith("‘")

    # PSD2's own real Article 4 has only one paragraph (the definitions
    # list) — no genuine "004.005" of its own, confirming "004.005" here is
    # purely a borrowed id from the OTHER document (2002/65/EC), not a
    # collision this document's own structure could be confused with.
    assert [p.number for p in articles["4"].paragraphs] == ["1"]


def test_annex_i_point_with_lead_span_and_nested_points(annexes):
    """Annex I items 3/4 have their lead text in a bare <span> (like Annex
    V/VI's infringement lists elsewhere) immediately followed by their own
    nested (a)/(b)/(c) point tables. The previous "span with no nested
    table" fallback never fired here (nested tables made content_children
    non-empty), and the walk that builds lead/trailing text didn't look
    for "span" at all — silently dropping the lead sentence and leaving
    only the sub_points. Found via QA fan-out (2026-09-04, GitHub issue #2).
    """
    part = annexes["anx_I"].parts[0]
    items = {item.id: item for item in part.items}
    assert items["anx_I.001.point_3"].text == (
        "Execution of payment transactions, including transfers of funds on "
        "a payment account with the user’s payment service provider or "
        "with another payment service provider:"
    )
    assert len(items["anx_I.001.point_3"].sub_points) == 3
    assert items["anx_I.001.point_4"].text == (
        "Execution of payment transactions where the funds are covered by "
        "a credit line for a payment service user:"
    )
    assert len(items["anx_I.001.point_4"].sub_points) == 3


def test_annex_ii_title_in_separate_oj_ti_tbl_paragraph(annexes):
    """Annex II's title ('CORRELATION TABLE') lives in its own
    <p class="oj-ti-tbl"><span class="oj-bold">...</span></p> immediately
    after the 'ANNEX II' label — a third title-placement shape beyond the
    existing "second oj-doc-ti paragraph" and "oj-ti-grseq-1 fold-in"
    cases, previously silently dropped entirely (matched neither the
    oj-doc-ti pair check nor the main loop's oj-ti-grseq-1/oj-normal
    checks). Found via QA fan-out (2026-09-04, GitHub issue #2).
    """
    assert annexes["anx_II"].title == "CORRELATION TABLE"
    assert annexes["anx_II"].data_table is not None


def test_article_111_point_quoted_text_matches_dora_precedent(articles):
    """Art 111(1)(a) quotes replacement text for Directive 2009/110/EC
    Art 3(1) inside a proper (1)/(a) point-table hierarchy (unlike Art 110,
    which has no point table at all and so falls through to the
    unnumbered-article-body path instead). Flagged by a QA fan-out pass as
    'inconsistent' with Art 110's two-paragraph split — it isn't a bug:
    this is the exact same point-level concatenation behaviour already
    established and tested for DORA's amendment articles
    (test_amendment_article_quoted_replacement_text_not_dropped) — the
    instruction and quoted text share one point's content cell with no
    table between them, so they correctly join into one `text`, and the
    trailing footnote citation is correctly excluded.
    """
    point_1a = articles["111"].paragraphs[0].points[0].sub_points[0]
    assert point_1a.id == "111.001.point_1.point_a"
    assert point_1a.text.startswith("paragraph 1 is replaced by the following:")
    assert "‘1." in point_1a.text
    assert "shall apply to electronic money institutions" in point_1a.text
    # Footnote citation text must not leak into the point's substantive text.
    assert "OJ L" not in point_1a.text
