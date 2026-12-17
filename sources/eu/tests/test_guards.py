"""Guard-rail / error-path tests from the 2026-07-07 adversarial audit.

These test that the parser FAILS LOUDLY on malformed shapes no real fixture
has hit yet, not that it produces correct content — there is no real EUR-Lex
document to pull a "table before any <p>" or "3-cell recital" fixture from,
by definition (a real published regulation shouldn't have those shapes). A
small hand-built BeautifulSoup snippet is the right tool here specifically
because there's no error to regression-test against in real content. This is
the one deliberate exception to "never synthetic HTML." Content-correctness
tests belong in test_core.py/test_dora.py/test_gdpr.py against real source
documents, not here.
"""

import pytest
from bs4 import BeautifulSoup

from sources.eu.core import _parse_unnumbered_article_body, parse_articles, parse_recitals
from sources.eu.points import parse_point_table


def _soup(html):
    return BeautifulSoup(html, "html.parser")


def test_table_before_any_p_in_unnumbered_article_raises():
    """Finding 3: the old code silently dropped a <table> arriving before
    any <p> in an unnumbered article body (current is None, falls through
    the if/elif with no else). Now raises instead.
    """
    div = _soup(
        """
        <div>
          <table><tbody><tr>
            <td><p class="oj-normal">(a)</p></td>
            <td><p class="oj-normal">some point text</p></td>
          </tr></tbody></table>
          <p class="oj-normal">a lead paragraph that comes too late</p>
        </div>
        """
    ).div
    with pytest.raises(ValueError, match="table appears before any"):
        _parse_unnumbered_article_body(div, 999)


def test_recital_with_more_than_two_cells_raises():
    """Finding 5: parse_recitals assumes exactly 2 <td> per recital table.
    Every real recital in MiCA/DORA/GDPR is a flat 2-cell layout, but a
    recital with a nested sub-list (extra <td>s) would silently need a
    different extraction rule — raise loudly rather than guess.
    """
    soup = _soup(
        """
        <div class="eli-subdivision" id="rct_999">
          <table><tbody><tr>
            <td>(999)</td>
            <td><p>lead text</p></td>
            <td><p>an unexpected third cell</p></td>
          </tr></tbody></table>
        </div>
        """
    )
    with pytest.raises(ValueError, match="expected 2 table cells"):
        parse_recitals(soup)


def test_point_key_with_u201b_quote_mark():
    """Finding 6: _QUOTE_CHARS previously only stripped U+2018/U+2019
    (confirmed present in mica.html point keys) but not U+201B (SINGLE
    HIGH-REVERSED-9 QUOTATION MARK, confirmed present in mica.html's prose,
    though not yet inside a real point-key cell) or the double-curly
    U+201C/U+201D. Widened so a future quoted amendment list opening with
    any of these doesn't crash with "unrecognized point key".
    """
    table = _soup(
        """
        <table><tbody><tr>
          <td><p class="oj-normal">‛15.</p></td>
          <td><p class="oj-normal">a quoted replacement item</p></td>
        </tr></tbody></table>
        """
    ).table
    point = parse_point_table(table, "999.001")
    assert point.key == "15"
    assert point.text == "a quoted replacement item"


@pytest.mark.parametrize("position, body", [
    ("before", '<p class="oj-normal">Introduction</p>'),
    ("between", '<p class="oj-normal">Interleaved prose</p>'),
    ("after", "<table><tr><td>Data</td></tr></table>"),
    ("after", "<div>Unrecognised block</div>"),
    ("after", "Bare prose"),
])
def test_unmapped_body_in_numbered_article_raises(position, body):
    soup = _soup(f"""
        <div class="eli-subdivision" id="art_7">
          {body if position == "before" else ""}
          <div id="007.001"><p>1. First</p></div>
          {body if position == "between" else ""}
          <div id="007.002"><p>2. Second</p></div>
          {body if position == "after" else ""}
        </div>
    """)
    with pytest.raises(ValueError, match="article 7: unsupported"):
        parse_articles(soup)


def _dash_table(text):
    return (
        '<table><tbody><tr><td><p class="oj-normal">&#8212;</p></td>'
        f'<td><p class="oj-normal">{text}</p></td></tr></tbody></table>'
    )


def test_dash_bullets_get_distinct_ids_in_unnumbered_article():
    """Item 2 of issue 11: every unlettered dash in an unnumbered article
    used to become `bullet_0`, so all ids collided."""
    div = _soup(
        f'<div><p class="oj-normal">The following apply:</p>'
        f'{_dash_table("one")}{_dash_table("two")}{_dash_table("three")}</div>'
    ).div
    (para,) = _parse_unnumbered_article_body(div, 7)
    ids = [p.id for p in para.points]
    assert ids == [
        "007.001.point_bullet_1",
        "007.001.point_bullet_2",
        "007.001.point_bullet_3",
    ]
    assert [p.text for p in para.points] == ["one", "two", "three"]


def test_dash_bullets_get_distinct_ids_in_annex_part():
    """Same bug at the annexes.py call site; ids restart per Part."""
    from sources.eu.annexes import parse_annexes

    html = (
        '<div class="eli-container" id="anx_I">'
        '<p class="oj-doc-ti">ANNEX I</p><p class="oj-doc-ti">TITLE</p>'
        '<p class="oj-ti-grseq-1">Part A</p>'
        f'{_dash_table("one")}{_dash_table("two")}'
        '<p class="oj-ti-grseq-1">Part B</p>'
        f'{_dash_table("three")}{_dash_table("four")}'
        "</div>"
    )
    (annex,) = parse_annexes(_soup(html))
    ids = [i.id for part in annex.parts for i in part.items]
    assert len(ids) == 4 and len(set(ids)) == 4
    assert [i.key for i in annex.parts[0].items] == ["bullet_1", "bullet_2"]
