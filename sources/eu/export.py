"""Dump a parsed regulation's recitals/articles/annexes/definitions to JSON."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from common.tagging import tag_usages
from sources.eu.annexes import parse_annexes
from sources.eu import consolidated
from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.definitions import extract_definitions
from sources.eu.resolve import UnresolvableReference, resolve


def act_celex(soup):
    """The CELEX of an original act, read from its own title ("REGULATION (EU) 2023/1114 OF ...").

    None when the page has no such title (a consolidated text names a dated
    version, whose CELEX is its file name) or the title is not a citation.
    """
    title = soup.find("p", class_="oj-doc-ti")
    try:
        return resolve(title.get_text(" ", strip=True)) if title else None
    except UnresolvableReference:
        return None


def to_json(html_path):
    soup = load(html_path)
    lead_text = None
    if consolidated.is_consolidated(soup):
        # No recitals in a consolidated text, and no article titles, so the
        # Definitions article is found by its lead sentence.
        recitals = []
        articles = consolidated.parse_articles(soup)
        annexes = consolidated.parse_annexes(soup)
        lead_text = r"following definitions apply"
    else:
        recitals = parse_recitals(soup)
        articles = parse_articles(soup)
        annexes = parse_annexes(soup)
        if not (recitals or articles or annexes):
            raise ValueError(f"{html_path}: no recitals, articles or annexes recognised")

    # extract_definitions already returns [] for a document with no
    # Definitions article of its own (the normal case for delegated/
    # implementing regulations, which inherit definitions from their parent
    # regulation) — no exception handling needed here. It still raises for
    # genuine ambiguity (e.g. more than one Definitions article, or a
    # definition that doesn't match the expected pattern), and that should
    # propagate, not be swallowed.
    definitions = extract_definitions(articles, lead_text)
    recitals, articles, annexes = tag_usages(recitals, articles, annexes, definitions)

    celex = act_celex(soup)
    return {
        **({"celex": celex} if celex else {}),
        "recitals": [asdict(r) for r in recitals],
        "articles": [asdict(a) for a in articles],
        "annexes": [asdict(a) for a in annexes],
        "definitions": [asdict(d) for d in definitions],
    }


if __name__ == "__main__":
    html_path = sys.argv[1] if len(sys.argv) > 1 else "source_documents/mica.html"
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    data = to_json(html_path)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"wrote {out_path}")
    else:
        print(text)
