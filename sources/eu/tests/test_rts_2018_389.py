"""Commission Delegated Regulation (EU) 2018/389 (SCA RTS, 32018R0389),
ingested on demand through sources.eu.ingest — pinned against the real
EUR-Lex capture. Skips if the document hasn't been fetched."""

import pytest

from sources.eu.annexes import parse_annexes
from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.tests.conftest import require_source_document

HTML = "source_documents/32018R0389.html"


@pytest.fixture(scope="module")
def root():
    return load(require_source_document(HTML))


def test_counts(root):
    assert len(parse_recitals(root)) == 30
    assert len(parse_articles(root)) == 38
    assert len(parse_annexes(root)) == 1  # the reference fraud-rate table


def test_article_4_1_authentication_code(root):
    art = {a.number: a for a in parse_articles(root)}["4"]
    assert art.title == "Authentication code"
    para = [p for p in art.paragraphs if p.number == "1"][0]
    assert para.label == "Article 4(1)"
    assert para.text.startswith(
        "Where payment service providers apply strong customer authentication "
        "in accordance with Article 97(1) of Directive (EU) 2015/2366"
    )
