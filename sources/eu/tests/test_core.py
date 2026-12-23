"""Regression fixtures from the verify loop, hand-checked against the real
PDF ground truth (source_documents/mica.pdf / mica.txt).
"""

from pathlib import Path

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.core import load, parse_articles, parse_recitals

MICA_HTML = "source_documents/mica.html"


@pytest.fixture(scope="module")
def articles():
    return {a.number: a for a in parse_articles(load(require_source_document(MICA_HTML)))}


@pytest.fixture(scope="module")
def recitals():
    return {r.number: r for r in parse_recitals(load(require_source_document(MICA_HTML)))}


def test_recital_1_text(recitals):
    assert recitals[1].text.startswith(
        "It is important to ensure that Union legislative acts on financial services"
    )
    assert recitals[1].text.endswith("new employment opportunities for Union citizens.")


def test_article_1_baseline(articles):
    art_1 = articles["1"]
    assert art_1.title == "Subject matter"
    assert len(art_1.paragraphs) == 2
    para_2 = art_1.paragraphs[1]
    assert len(para_2.points) == 5
    assert para_2.points[0].key == "a"
    assert para_2.points[0].text.startswith("transparency and disclosure requirements")


def test_article_6_lettered_points(articles):
    """Confirmed edge case 1: lettered sub-points have no native id."""
    art_6 = articles["6"]
    para_1 = art_6.paragraphs[0]
    assert [p.key for p in para_1.points] == list("abcdefghij")
    assert para_1.points[3].id == "006.001.point_d"
    assert para_1.points[3].text == "information about the crypto-asset project;"


def test_article_6_footnote_spacing(articles):
    """Regression for the get_text(strip=True) word-gluing bug — verified
    against the PDF (Art 6(7)(d), footnote 36): 'Council (36) or any other'.
    """
    art_6 = articles["6"]
    para_7 = [p for p in art_6.paragraphs if p.number == "7"][0]
    point_d = [p for p in para_7.points if p.key == "d"][0]
    assert "Council (36) or any other offer document" in point_d.text
    assert "Council(36)or" not in point_d.text


def test_article_8_multi_paragraph_clause(articles):
    """Confirmed edge case 2: a single numbered clause can span multiple <p>."""
    art_8 = articles["8"]
    para_6 = [p for p in art_8.paragraphs if p.number == "6"][0]
    assert para_6.text.startswith("Offerors and persons seeking admission to trading")
    assert "The competent authority of the home Member State shall notify" in para_6.text


def test_unnumbered_article_single_paragraph_with_points(articles):
    """Found via QA fan-out: Art 54 has no 'N.' numbering at all — one lead
    <p> plus lettered-point <table>s directly in the article div. Silently
    returning an empty paragraph list here was the actual bug found.
    """
    art_54 = articles["54"]
    assert len(art_54.paragraphs) == 1
    assert art_54.paragraphs[0].text.startswith("Funds received by issuers of e-money tokens")
    assert [p.key for p in art_54.paragraphs[0].points] == ["a", "b"]


def test_unnumbered_article_multiple_separate_paragraphs(articles):
    """Art 101: two standalone unnumbered sentences are two separate
    paragraphs, not merged into one blob (unlike Art 8(6)'s trailing <p>,
    which continues an explicitly numbered paragraph).
    """
    art_101 = articles["101"]
    assert len(art_101.paragraphs) == 2
    assert "Regulation (EU) 2016/679" in art_101.paragraphs[0].text
    assert "Regulation (EU) 2018/1725" in art_101.paragraphs[1].text


def test_unnumbered_article_points_attach_to_preceding_paragraph(articles):
    """Art 141: a lead <p>, then a second <p> introducing its own lettered
    list — points must attach to the second paragraph, not the first.
    """
    art_141 = articles["141"]
    assert len(art_141.paragraphs) == 2
    assert len(art_141.paragraphs[0].points) == 0
    assert [p.key for p in art_141.paragraphs[1].points] == list("abcdefghijklm")


def test_unnumbered_article_closing_sentence_after_list_is_trailing_text(articles):
    """Art 141's closing sentence ("Competent authorities shall provide
    ESMA with the information...") comes right after the 13-item lettered
    list — same "closing sentence after a list" shape as the
    numbered-paragraph trailing_text fix, so it attaches to paragraph 2
    rather than becoming a spurious third paragraph. The distinguishing
    signal from Art 101's genuinely-separate sentences (no list at all
    between them) is purely structural: only fires when a <p> follows a
    paragraph that already has its own point table(s).
    """
    art_141 = articles["141"]
    para_2 = art_141.paragraphs[1]
    assert para_2.trailing_text.startswith(
        "Competent authorities shall provide ESMA with the information "
        "necessary for the preparation of the report"
    )


def test_deeper_sub_clause_nesting_article_3(articles):
    """Art 3 point 16 ('crypto-asset service') has 10 lettered sub-points
    (a)-(j) — previously silently flattened into the parent's text field
    (find_all("p") without recursive=False pulled grandchild text in too).
    """
    art_3 = articles["3"]
    point_16 = [p for p in art_3.paragraphs[0].points if p.key == "16"][0]
    assert point_16.text == (
        "‘crypto-asset service’ means any of the following services and "
        "activities relating to any crypto-asset:"
    )
    assert [sp.key for sp in point_16.sub_points] == list("abcdefghij")


def test_three_level_nesting_with_dash_bullets_article_17(articles):
    """Art 17(1)(b)(ii): letter -> roman numeral -> unlabeled dash bullets.
    Dash bullets have no printed key at all, so positional numbering
    (bullet_1, bullet_2) is the one legitimate exception to "never
    positional" — there's no label to lose in the first place.
    """
    art_17 = articles["17"]
    point_b = [p for p in art_17.paragraphs[0].points if p.key == "b"][0]
    assert [sp.key for sp in point_b.sub_points] == [
        "i", "ii", "iii", "iv", "v", "vi", "vii", "viii",
    ]
    sub_ii = [sp for sp in point_b.sub_points if sp.key == "ii"][0]
    assert len(sub_ii.sub_points) == 2
    assert [sp.key for sp in sub_ii.sub_points] == ["bullet_1", "bullet_2"]
    assert sub_ii.sub_points[1].text == "an e-money token;"


def test_amendment_article_quoted_point_keys(articles):
    """Art 146/147: amendment articles quote a replacement list from ANOTHER
    document's Annex, using 'N.' (not '(N)') with a leading quote mark on
    the item that opens the quotation.
    """
    art_146 = articles["146"]
    assert [p.key for p in art_146.paragraphs[0].points] == ["15", "16", "17"]


def test_article_16_paragraph_2_trailing_text_after_point_list(articles):
    """Found via adversarial audit (2026-07-07): Art 16(2)'s div is
    structured <p>(lead)<table>(a)<table>(b)<p>(closing) — a closing
    sentence AFTER the point list, not another continuation before it. The
    old code collected all direct <p> into one flat list regardless of
    table position, gluing the closing sentence onto the lead ("...shall
    not apply where: Where this paragraph applies, issuers shall..."),
    corrupting reading order for a legal-citation tool. Now split into
    `text` (lead only) and `trailing_text` (the closing sentence).
    """
    art_16 = articles["16"]
    para_2 = [p for p in art_16.paragraphs if p.number == "2"][0]
    assert para_2.text == "Paragraph 1 shall not apply where:"
    assert [p.key for p in para_2.points] == ["a", "b"]
    assert para_2.trailing_text.startswith(
        "Where this paragraph applies, issuers of asset-referenced tokens "
        "shall draw up a crypto-asset white paper"
    )


def test_export_records_the_acts_own_celex_from_its_title():
    from bs4 import BeautifulSoup
    from sources.eu.export import act_celex

    def soup(title):
        return BeautifulSoup(f'<p class="oj-doc-ti">{title}</p>', "html.parser")

    assert act_celex(soup("REGULATION (EU) 2023/1114 OF THE EUROPEAN PARLIAMENT")) == "32023R1114"
    assert act_celex(soup("COMMISSION DELEGATED REGULATION (EU) 2025/292")) == "32025R0292"
    assert act_celex(soup("DIRECTIVE 2009/110/EC OF THE EUROPEAN PARLIAMENT")) == "32009L0110"
    assert act_celex(soup("Corrigendum to Regulation (EU) 2023/1114 of the European Parliament")) is None
    assert act_celex(soup("REGULATION (EEC) No 2092/91 of 24 June 1991")) is None  # two-digit year: not guessed
    assert act_celex(soup("COUNCIL REGULATION (EU) No 575/2013")) is None  # unsupported issuer prefix: not guessed
    assert act_celex(soup("REGULATION (EU) No 575/2013 OF THE EUROPEAN PARLIAMENT")) == "32013R0575"
    assert act_celex(soup("Not a citation")) is None
    assert act_celex(BeautifulSoup("<p>no title</p>", "html.parser")) is None


def test_point_with_two_sub_lists_gets_distinct_sub_point_ids():
    """MiFID II Art 4(1)(1) has an (a)/(b) list, a sentence, then its own
    (a)/(b) list inside one point; ids must not repeat (#98)."""
    from bs4 import BeautifulSoup

    from sources.eu.points import parse_point_table

    def row(key, body):
        return f"<table><tbody><tr><td><p>({key})</p></td><td><p>{body}</p></td></tr></tbody></table>"

    html = (
        "<table><tbody><tr><td><p>(1)</p></td><td><p>lead</p>"
        + row("a", "x") + row("b", "y") + "<p>However,</p>" + row("a", "z") + row("b", "w")
        + "</td></tr></tbody></table>"
    )
    point = parse_point_table(BeautifulSoup(html, "html.parser").table, "004.001")
    assert [p.id for p in point.sub_points] == [
        "004.001.point_1.point_a",
        "004.001.point_1.point_b",
        "004.001.point_1.grp1.point_a",
        "004.001.point_1.grp1.point_b",
    ]


def test_article_6_3_mandatory_statement_is_kept_in_order():
    """Real MiCA Art 6(3) markup: the mandatory statement sits in a wrapper
    <div> inside the paragraph; the walker used to drop it, leaving only the
    sentence that refers to it."""
    soup = load(Path(__file__).parent / "fixtures" / "wrapper_div_statement.html")
    para = parse_articles(soup)[0].paragraphs[0]
    statement = (
        "\u2018This crypto-asset white paper has not been approved by any competent "
        "authority in any Member State of the European Union."
    )
    assert statement in para.text
    assert para.text.index(statement) < para.text.index("Where the crypto-asset white paper")
