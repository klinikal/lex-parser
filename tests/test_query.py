"""Query tool tests against cached output and an isolated citation fixture."""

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


def test_search_follows_gateway_owners_even_when_generated_ids_collide(monkeypatch):
    data = {
        "recitals": [{"id": "r", "number": 1, "text": "Preamble"}],
        "articles": [{
            "id": "005", "number": "5", "title": "Heading", "trailing_text": "Conclusion",
            "paragraphs": [{
                "id": "005-closing", "text": "Lead", "trailing_text": "Exception",
                "terms_used": [{"term": "Exception"}],
                "points": [{"id": "p", "text": "Condition"}],
            }],
        }],
        "annexes": [{
            "id": "ann", "title": "Thresholds", "data_table": [["Capital"]],
            "parts": [{"title": "Rates", "trailing_text": "Qualification", "items": []}],
        }],
    }
    monkeypatch.setattr(query, "_load_all_regulations", lambda: {"example": data})
    for word, citation in [
        ("Heading", "005-title"), ("Conclusion", "005-closing-2"),
        ("Lead", "005-closing"), ("Exception", "005-closing-closing"),
        ("Condition", "p"), ("Thresholds", "ann-title"), ("Capital", "ann-table"),
        ("Rates", "ann-part-1-title"), ("Qualification", "ann-text-1"),
    ]:
        (hit,) = query.search([word])
        assert hit["citation_id"] == citation
        assert (hit["article_number"], hit["article_title"]) == (
            (None, "Thresholds") if citation.startswith("ann") else ("5", "Heading")
        )
    (recital,) = query.search(["Preamble"])
    assert (recital["citation_id"], recital["article_title"]) == ("r", "Recital")
    # Tags on a paragraph cover its lead and closing text together.
    (usage,) = query.usages("Exception")
    assert usage["citation_id"] == "005-closing"
