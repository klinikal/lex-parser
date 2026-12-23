"""JMLSG tables read cell by cell (`JmlsgLayout.read_tagged_tables`): rows and cells are the PDF's own table tags. That every
tagged cell of every table is served whole, and each row's cells in order, is `common/tests/test_table_cells_documents.py`
(documents tier); these are the three tables that were wrong, read off their pages."""

from sources.jmlsg.tests.conftest import FIXTURES_DIR, _build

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


def test_a_risk_table_that_was_not_cell_read_is_read_by_cell_in_part_2_8_5_page_96():
    # "Customers represented Medium These tend to be subject to Evidence of official Low by a third party ..."
    text = _text("jmlsg-part-2", "JMLSG-Part-II.pdf", "p8.5")
    assert "Customers represented by a third party | Medium | These tend to be subject to court approval" in text
