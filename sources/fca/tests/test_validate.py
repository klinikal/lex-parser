"""validate.check_citation against the real output/fca/cobs/cobs4.json
cache — real quote passes, wrong quote and fabricated citation both
correctly fail."""

import pytest

from sources.fca.tests.conftest import require_fca_chapter
from sources.fca.validate import check_citation

_REAL_QUOTE = (
    "require that any financial promotion relating to a restricted mass "
    "market investment includes a prescribed form of risk warning"
)


def test_existing_citation_with_real_quote():
    require_fca_chapter("cobs4")
    result = check_citation("COBS 4.12A.1", quote=_REAL_QUOTE)
    assert result["exists"] is True
    assert result["quote_found"] is True


def test_existing_citation_with_wrong_quote():
    require_fca_chapter("cobs4")
    result = check_citation(
        "COBS 4.12A.1", quote="firms must always act in the interests of shareholders"
    )
    assert result["exists"] is True
    assert result["quote_found"] is False


@pytest.mark.fca_network
def test_fabricated_citation():
    # A chapter_id that isn't cached goes live (400 invalid chapter_id,
    # then a tree-walk fallback that also fails) — needs a real token.
    require_fca_chapter("cobs4")
    result = check_citation("COBS 99.99.99")
    assert result["exists"] is False
    assert result["quote_found"] is None


def test_existence_only_check_has_no_quote_found_verdict():
    require_fca_chapter("cobs4")
    result = check_citation("COBS 4.12A.1")
    assert result["exists"] is True
    assert result["quote_found"] is None


@pytest.mark.parametrize("quote", ["", " \t\n"])
def test_blank_text_is_never_evidence(monkeypatch, quote):
    monkeypatch.setattr("sources.fca.validate.lookup", lambda _: {"Content": "Some text"})
    assert check_citation("COBS 4.12A.1", quote)["quote_found"] is False
