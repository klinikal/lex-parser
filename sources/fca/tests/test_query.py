"""FTS5 search over the real output/fca/cobs/cobs4.json cache, plus
regression tests for two findings: an embedded double
quote crashing FTS5 with invalid syntax, and HTML entities surviving
strip_html unescaped."""

from sources.fca.query import search, strip_html
from sources.fca.tests.conftest import require_fca_chapter


def test_search_surfaces_restricted_mass_market_investments():
    require_fca_chapter("cobs4")
    hits = search("restricted mass market investments")
    names = {h["provision_name"] for h in hits}
    assert "COBS 4.12A.1" in names


def test_search_no_query_returns_empty():
    assert search() == []


def test_search_with_embedded_double_quote_does_not_raise():
    require_fca_chapter("cobs4")
    # Previously raised sqlite3.OperationalError — an unescaped `"` broke
    # the FTS5 quoted-phrase syntax.
    search('a "quoted phrase" inside a query')


def test_strip_html_decodes_entities():
    assert strip_html("Ts &amp; Cs apply&nbsp;here") == "Ts & Cs apply here"
    assert strip_html("<p>fees &amp; charges</p>") == "fees & charges"
