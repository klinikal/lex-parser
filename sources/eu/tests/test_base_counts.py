"""Recital and article counts of the four fully QA'd base instruments.

One table instead of a copy per regulation file. Skips per document when
its HTML capture is absent, exactly as the per-file tests did.
"""

import pytest

from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.tests.conftest import require_source_document

# slug: (recitals, articles)
BASE_COUNTS = {
    "mica": (119, 149),  # Regulation (EU) 2023/1114
    "dora": (106, 64),  # Regulation (EU) 2022/2554
    "gdpr": (173, 99),  # Regulation (EU) 2016/679
    "psd2": (113, 117),  # Directive (EU) 2015/2366
}


@pytest.mark.parametrize("slug", BASE_COUNTS)
def test_recital_and_article_counts(slug):
    root = load(require_source_document(f"source_documents/{slug}.html"))
    recitals, articles = BASE_COUNTS[slug]
    assert len({r.number for r in parse_recitals(root)}) == recitals
    assert len({a.number for a in parse_articles(root)}) == articles
