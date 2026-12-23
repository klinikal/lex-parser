"""JMLSG tables read cell by cell (`JmlsgLayout.read_tagged_tables`): rows and cells are the PDF's own table tags. That every
tagged cell of every table is served whole, and each row's cells in order, is `common/tests/test_table_cells_documents.py`
(documents tier); these are the three tables that were wrong, read off their pages."""

import pytest

from sources.jmlsg.tests.conftest import FIXTURES_DIR, _build

# every test here reads a licensed PDF that is not in the repository
pytestmark = pytest.mark.documents

_BUILT = {}


def _body(slug, pdf):
    if slug not in _BUILT:
        _BUILT[slug] = _build(slug, FIXTURES_DIR / pdf)
    return _BUILT[slug]


def _text(slug, pdf, unit):
    _, data, _ = _body(slug, pdf)
    return next(p["text"] for a in data["articles"] for p in a["paragraphs"] if p["id"] == unit)


def test_the_residual_risk_is_its_own_cell_in_part_2_8_5():
    # it used to land inside the mitigation sentence: "... will be performed on the third party. Low"
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p8.5")
    assert "performed on the third party. | Low Ability to pay in or withdraw cash" in text
    assert "third party. Low" not in text


def test_the_industry_standard_and_risk_mitigation_words_of_8_5_each_stay_in_their_own_cell():
    # the two columns touch, so their words used to alternate along the first line of three rows
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p8.5")
    assert "| No receipt or payment in cash is possible. For retail investors, products intended for medium to long term" in text
    assert "Intermediary/distributor business can be large in value, but these are normally other regulated firms" in text


def test_the_last_row_of_the_20_29_table_keeps_its_label_in_the_first_column():
    # the PDF tags the label second, after an empty cell; it is printed first (p248, read by eye)
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p20.29")
    assert "Any other investment manager | 1. The investment manager is a customer requiring CDD." in text
    assert "| Any other investment manager" not in text


def test_the_end_of_a_first_cell_that_runs_over_the_page_stays_in_the_first_column_of_7_32():
    # the PDF tags "assignment of a member's interest ..." third; it is printed first, the end of row 5's label (p74, read by eye)
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p7.32")
    assert "ML Regs 37(3) assignment of a member’s interest under the scheme (see footnote 9) | | 6 Pensions annuities" in text


def test_a_risk_table_that_was_not_cell_read_is_read_by_cell_in_part_2_8_5_page_96():
    # "Customers represented Medium These tend to be subject to Evidence of official Low by a third party ..."
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p8.5")
    assert "Customers represented by a third party | Medium | These tend to be subject to court approval" in text


def test_a_neighbouring_number_in_part_2s_retired_lists_fails_the_gate():
    """The parser would use a wrong list too, and every id would agree with it: only the served words give it away."""
    from dataclasses import asdict, replace

    from common.invariants import _retired_number_problems
    from common.narrative import split

    body, data, doc = _body("jmlsg-part-2", "JMLSG-Part-II.pdf")
    assert _retired_number_problems(data["articles"], doc.scheme) == []
    for name in ("retired_positions", "retired_unnumbered"):
        ((right, words),) = getattr(doc.scheme, name)
        for n in {right + k for k in range(-4, 11)} - {right}:  # (the near ones: a common word would also be found there)
            wrong = replace(doc.scheme, **{name: ((n, words),)})
            assert _retired_number_problems([asdict(a) for a in split(body, wrong).articles], wrong), (name, n)


@pytest.mark.parametrize("slug, pdf", [("jmlsg-part-2", "JMLSG-Part-II.pdf"), ("jmlsg-part-3", "JMLSG-Part-III.pdf")])
def test_the_text_around_a_table_is_still_compared_with_poppler(slug, pdf):
    """Only the table read by cell is left out of the reading-order check: two lines swapped elsewhere on its page are seen."""
    from dataclasses import replace

    from sources.jmlsg.order_check import order_problems

    body, _, doc = _body(slug, pdf)
    rows = {i for tables in body.cell_tables.values() for t in tables for i in t[2]}
    assert set(order_problems(body, doc, FIXTURES_DIR / pdf)) == set(doc.layout.cell_order_pages)
    lines, damaged = list(body.lines), set()
    for page in set(body.cell_tables) - set(doc.layout.cell_order_pages):
        around = [i for i, p in enumerate(body.pages) if p == page and i not in rows and len(lines[i]) > 30]
        if len(around) > 1:
            lines[around[0]], lines[around[-1]] = lines[around[-1]], lines[around[0]]
            damaged.add(page)
    changed = replace(body, lines=lines)
    for name in ("pages", "footnote_pages", "footnote_printed", "page_notes", "margin_rows", "cell_tables"):
        setattr(changed, name, getattr(body, name))
    assert damaged and damaged <= set(order_problems(changed, doc, FIXTURES_DIR / pdf))
