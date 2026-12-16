"""Query tool tests — against the real output/*.json files, since that's
what common.query actually loads (not synthetic data)."""

from conftest import require_output_json
from common import query


def test_define_exact_term():
    require_output_json("mica")
    results = query.define("crypto-asset", regulation="mica")
    assert len(results) == 1
    assert results[0]["citation_id"] == "003.001.point_5"


def test_define_matches_alias():
    """'DLT' is an alias of 'distributed ledger technology' — must resolve
    to the same entry, not require the canonical term.
    """
    require_output_json("mica")
    results = query.define("DLT", regulation="mica")
    assert len(results) == 1
    assert results[0]["term"] == "distributed ledger technology"


def test_define_unknown_term_returns_empty():
    assert query.define("not a real defined term at all") == []


def test_usages_finds_real_citation():
    """'Lead Overseer' is a real DORA-defined term used dozens of times
    across the document (confirmed during the definitions-tagging work)."""
    require_output_json("dora")
    results = query.usages("Lead Overseer", regulation="dora")
    citation_ids = {r["citation_id"] for r in results}
    assert len(citation_ids) > 10
    assert all(r["regulation"] == "dora" for r in results)


def test_search_finds_relevant_articles_via_query_expansion():
    """The 'tell me about safeguarding' case from the design discussion —
    query expansion (multiple terms) surfaces the custody articles even
    though 'safeguarding' alone doesn't appear in most of them.
    """
    require_output_json("mica")
    results = query.search(
        ["safeguarding", "custody"], regulation="mica", limit=10
    )
    assert len(results) > 0
    article_numbers = {r["article_number"] for r in results}
    # Art 75 = "Providing custody and administration of crypto-assets..."
    assert "75" in article_numbers


def test_search_respects_regulation_filter():
    require_output_json("gdpr")
    results = query.search(["personal data"], regulation="gdpr", limit=50)
    assert all(r["regulation"] == "gdpr" for r in results)
