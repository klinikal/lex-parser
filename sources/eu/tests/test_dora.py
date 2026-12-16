"""Regression fixtures from the DORA verify loop (Epic 6 — first generalisation
test of the parser beyond MiCA), hand-checked against the real PDF ground truth
(source_documents/dora.pdf / dora.txt) and raw HTML.
"""

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.core import load, parse_articles, parse_recitals

DORA_HTML = "source_documents/dora.html"


@pytest.fixture(scope="module")
def articles():
    return {a.number: a for a in parse_articles(load(require_source_document(DORA_HTML)))}


@pytest.fixture(scope="module")
def recitals():
    return {r.number: r for r in parse_recitals(load(require_source_document(DORA_HTML)))}


def test_recital_21_joins_two_p_as_one_prose_recital(recitals):
    """Confirmed via QA fan-out + direct HTML check: rct_21 has 2 direct <p>
    that read as one continuous recital (print line-wrap), not two distinct
    ideas — joining them is correct, not a bug.
    """
    assert recitals[21].text.startswith("In order to maintain full control over ICT risk")
    assert "Competent authorities should also maintain a vigilant" in recitals[21].text


def test_article_32_paragraph_4_second_subparagraph(articles):
    """Confirmed correct via cross-reference: Art 32(6) itself says 'the
    independent experts referred to in paragraph 4, second subparagraph' —
    proving the closing sentence after paragraph 4's point list genuinely
    belongs to paragraph 4, not a dropped/merged paragraph 5. Lives in
    `trailing_text`, not glued onto `text` (adversarial audit, 2026-07-07:
    the old flat concatenation corrupted reading order — "shall be composed
    of: The Oversight Forum may..." reads as one run-on sentence with the
    list's meaning lost in between).
    """
    para_4 = [p for p in articles["32"].paragraphs if p.number == "4"][0]
    assert para_4.text == "The Oversight Forum shall be composed of:"
    assert len(para_4.points) == 5
    assert para_4.trailing_text == (
        "The Oversight Forum may, where appropriate, seek the advice of "
        "independent experts appointed in accordance with paragraph 6."
    )


def test_amendment_article_paragraph_id_collision_not_double_counted(articles):
    """Art 60 amends Regulation (EU) No 648/2012 (EMIR) and quotes replacement
    text for "Article 26(3)" of that regulation — EUR-Lex reuses the literal
    paragraph-id pattern (026.003) for the quoted div, colliding with DORA's
    own real Art 26(3) div. Found via the initial as-is run raising
    ValueError on a quote-mark-prefixed lead <p>. Fix: paragraph divs are
    looked up as direct children of the article div only (recursive=False),
    since the quoted collision is nested several levels deep inside a point
    table, not a direct child of Art 60's own div.
    """
    art_60 = articles["60"]
    assert len(art_60.paragraphs) == 1
    assert art_60.paragraphs[0].text == "Regulation (EU) No 648/2012 is amended as follows:"

    # DORA's own real Article 26(3) is unaffected by the collision.
    para_3 = [p for p in articles["26"].paragraphs if p.number == "3"][0]
    assert para_3.text.startswith(
        "Where ICT third-party service providers are included in the scope of TLPT"
    )


def test_amendment_article_quoted_replacement_text_not_dropped(articles):
    """Found via QA fan-out: quoted replacement text for amended articles
    (Art 59-61) lives in a <div id="NNN.NNN"> sibling of the instruction <p>,
    not another <p> — the old code only read direct <p> children and
    silently dropped the entire quoted legal text. A trailing
    <p class="oj-note"> (footnote citation) must still be excluded.
    """
    art_60 = articles["60"]
    point_1a = art_60.paragraphs[0].points[0].sub_points[0]
    assert point_1a.id == "060.001.point_1.point_a"
    assert point_1a.text.startswith("paragraph 3 is replaced by the following:")
    assert "‘3." in point_1a.text
    assert "A CCP shall maintain and operate an organisational structure" in point_1a.text
    # Footnote citation text must not leak into the point's substantive text.
    assert "OJ L 333, 27.12.2022" not in point_1a.text


def test_article_20_point_a_trailing_text_after_subpoint_list(articles):
    """Found via adversarial audit (2026-07-07): Art 20(1)(a)'s content cell
    is structured <p>(lead)<table>(i)<table>(ii)<table>(iii)<p>(closing) —
    same trailing-sentence-after-a-list shape as Paragraph.trailing_text,
    but at the Point level. The old code glued the closing sentence
    ("When developing those draft regulatory technical standards, the ESAs
    shall...") straight onto the lead regardless of the sub-point table
    sitting between them.
    """
    art_20 = articles["20"]
    point_a = [p for p in art_20.paragraphs[0].points if p.key == "a"][0]
    assert point_a.text == "common draft regulatory technical standards in order to:"
    assert [sp.key for sp in point_a.sub_points] == ["i", "ii", "iii"]
    assert point_a.trailing_text.startswith(
        "When developing those draft regulatory technical standards, the ESAs shall"
    )


def test_amendment_article_deep_nesting_with_quoted_infringement_list(articles):
    """Art 60 point 6 -> point (a) quotes a replacement pair of infringement
    list items 3 levels deep — confirms the <div>-content fix also works
    through nested sub_points, not just the top-level point case.
    """
    art_60 = articles["60"]
    point_6 = art_60.paragraphs[0].points[5]
    point_6a = point_6.sub_points[0]
    assert point_6a.id == "060.001.point_6.point_a"
    assert len(point_6a.sub_points) == 2
    assert point_6a.sub_points[0].text.startswith(
        "a trade repository infringes Article 79(1)"
    )
