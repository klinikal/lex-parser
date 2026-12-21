"""Defined-terms glossary + usage tagging — verified against real source
documents (never synthetic HTML). See sources/eu/definitions.py for the design
rationale (stemming approach, why usages aren't stored as offsets).
"""

import pytest

from sources.eu.tests.conftest import require_source_document
from sources.eu.annexes import parse_annexes
from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.definitions import extract_definitions, tag_usages


@pytest.fixture(scope="module")
def mica():
    soup = load(require_source_document("source_documents/mica.html"))
    recitals, articles, annexes = parse_recitals(soup), parse_articles(soup), parse_annexes(soup)
    definitions = extract_definitions(articles)
    recitals, articles, annexes = tag_usages(recitals, articles, annexes, definitions)
    return {"recitals": recitals, "articles": articles, "annexes": annexes, "definitions": definitions}


@pytest.fixture(scope="module")
def gdpr():
    soup = load(require_source_document("source_documents/gdpr.html"))
    recitals, articles, annexes = parse_recitals(soup), parse_articles(soup), parse_annexes(soup)
    definitions = extract_definitions(articles)
    recitals, articles, annexes = tag_usages(recitals, articles, annexes, definitions)
    return {"recitals": recitals, "articles": articles, "annexes": annexes, "definitions": definitions}


def test_no_definitions_article_returns_empty_list_not_error():
    """Secondary legislation legitimately has no Definitions article of its
    own (inherits definitions from the parent regulation) — this must be a
    legitimate empty-list case, not an error (2026-07-08).
    """
    soup = load(require_source_document("source_documents/secondary/32024R1504.html"))
    articles = parse_articles(soup)
    assert extract_definitions(articles) == []


def test_glossary_counts():
    """MiCA/DORA/GDPR have 51/65/26 defined terms respectively — verified by
    hand against each regulation's real Definitions article (Art 3/3/4)
    before this was written, 142/142 matched with zero false positives
    outside that article.
    """
    for html, def_article, expected in [
        ("source_documents/mica.html", 3, 51),
        ("source_documents/dora.html", 3, 65),
        ("source_documents/gdpr.html", 4, 26),
    ]:
        soup = load(require_source_document(html))
        articles = parse_articles(soup)
        assert len(extract_definitions(articles)) == expected


def test_multi_term_alias_definition(mica):
    """MiCA Art 3 point 1: 'distributed ledger technology' or 'DLT' means...
    — both terms captured, DLT as an alias of the same definition.
    """
    defn = next(d for d in mica["definitions"] if d.term == "distributed ledger technology")
    assert defn.aliases == ["DLT"]
    assert defn.citation_id == "003.001.point_1"


def test_parenthetical_alias_definition_quoted_and_bare():
    """Found via the generic-invariants test suite (2026) on MiCA secondary
    legislation: two real parenthetical-alias shapes neither MiCA nor DORA/
    GDPR happened to use — '<term>' ('ALIAS') means... (quoted) and
    '<term>' (ALIAS) means... (bare, no quotes around the alias).
    """
    soup = load(require_source_document("source_documents/secondary/32025R0422.html"))
    definitions = extract_definitions(parse_articles(soup))
    weee = next(d for d in definitions if d.term == "waste electrical and electronic equipment")
    assert weee.aliases == ["WEEE"]

    soup = load(require_source_document("source_documents/secondary/32025R0885.html"))
    definitions = extract_definitions(parse_articles(soup))
    stor = next(d for d in definitions if d.term == "suspicious transaction and order report")
    assert stor.aliases == ["STOR"]


def test_are_means_of_variant_for_grammatically_plural_term():
    """Found via the generic-invariants test suite (2026): '‘electronic
    means’ are means of electronic equipment for...' — a term that's itself
    grammatically plural ("means") uses "are means of" instead of "means",
    in both 32024R2494 and 32025R0885.
    """
    soup = load(require_source_document("source_documents/secondary/32024R2494.html"))
    definitions = extract_definitions(parse_articles(soup))
    defn = next(d for d in definitions if d.term == "electronic means")
    assert defn.text.startswith("‘electronic means’ are means of electronic equipment")


def test_qualifier_phrase_before_means(gdpr):
    """GDPR Art 4 point 11: 'consent' OF THE DATA SUBJECT means... — the
    qualifier clause between the quoted term and "means" doesn't break
    extraction.
    """
    defn = next(d for d in gdpr["definitions"] if d.term == "consent")
    assert defn.citation_id == "004.001.point_11"
    assert defn.text.startswith("‘consent’ of the data subject means")


def test_definitions_article_second_paragraph_excluded(mica):
    """MiCA Art 3 has a second paragraph (a delegated-acts clause, zero
    points) after the definitions list — must not be mistaken for more
    definitions or cause extraction to fail.
    """
    assert len(mica["definitions"]) == 51


def test_self_reference_excluded_but_cross_reference_kept(mica):
    """Art 3's own 'crypto-asset' definition must not tag itself as using
    'crypto-asset', but its real cross-reference to 'distributed ledger
    technology' within the same definition text must still be tagged.
    """
    art_3 = next(a for a in mica["articles"] if a.number == "3")
    crypto_asset_point = next(p for p in art_3.paragraphs[0].points if p.key == "5")
    terms = {tu.term for tu in crypto_asset_point.terms_used}
    assert "crypto-asset" not in terms
    assert "distributed ledger technology" in terms


def test_real_article_usage_tagging(mica):
    """Art 1 ('Subject matter') references several defined terms in its
    scope-setting paragraph — a real, hand-verified sanity check that
    tagging works end to end, not just on the Definitions article itself.
    """
    art_1 = next(a for a in mica["articles"] if a.number == "1")
    para_1 = art_1.paragraphs[0]
    terms = {tu.term for tu in para_1.terms_used}
    assert "crypto-asset" in terms
    assert "asset-referenced token" in terms
    assert "crypto-asset service provider" in terms


def test_longest_match_wins_no_redundant_nested_tag():
    """DORA Art 31(9) mentions 'critical ICT third-party service provider' —
    must be tagged as that one (longer, more specific) term, not also
    separately as its nested shorter term 'ICT third-party service
    provider' for the same mention.
    """
    soup = load(require_source_document("source_documents/dora.html"))
    recitals, articles, annexes = parse_recitals(soup), parse_articles(soup), parse_annexes(soup)
    definitions = extract_definitions(articles)
    recitals, articles, annexes = tag_usages(recitals, articles, annexes, definitions)
    art_31 = next(a for a in articles if a.number == "31")
    para_9 = next(p for p in art_31.paragraphs if p.number == "9")
    assert "critical ICT third-party service provider" in para_9.text
    terms = [tu.term for tu in para_9.terms_used]
    assert terms.count("critical ICT third-party service provider") == 1
    assert "ICT third-party service provider" not in terms


@pytest.mark.parametrize(
    "text",
    [
        # MiFID II Art 4(1)(13) and Delegated Reg 2017/565 Art 2(1): a qualifier set off by commas.
        "‘small and medium-sized enterprises’ for the purposes of this Directive, means companies",
        "‘relevant person’ in relation to an investment firm, means any of the following:",
    ],
)
def test_definition_pattern_allows_comma_qualifier_before_means(text):
    from sources.eu.definitions import _DEF_RE

    assert _DEF_RE.match(text)
