"""Dump a parsed regulation's recitals/articles/annexes/definitions to JSON."""

import json
import re
import sys
from dataclasses import asdict

from common.atomic import write_text_atomic
from common.tagging import tag_usages
from sources.eu.annexes import parse_annexes
from sources.eu import consolidated
from sources.eu.core import load, parse_articles, parse_recitals
from sources.eu.definitions import extract_definitions
from sources.eu.resolve import UnresolvableReference, resolve


_TITLE_RE = re.compile(
    r"^(?:COMMISSION\s+)?(?:(?:DELEGATED|IMPLEMENTING)\s+)?(?P<type>REGULATION|DIRECTIVE|DECISION)\s+"
    r"(?P<ref>(?:\((?:EU|EC|EEC)\)\s*)?(?:\d{4}/\d{1,4}(?:/(?:EC|EU|EEC|Euratom))?"
    r"|No\s*\d{1,4}/\d{4}))\b",
    re.IGNORECASE,
)


def act_celex(soup):
    """The CELEX of an original act, read from its own title ("REGULATION (EU) 2023/1114 OF ...").

    Only a title that begins with the act type and its own four-digit-year
    number counts: a corrigendum, an old two-digit-year number ("No 2092/91")
    or anything else gives None. Consolidated texts have no `oj-doc-ti`
    title (checked on the cached 4MLD page and the consolidated fixture), so
    they get None; their CELEX is their file name.
    """
    title = soup.find("p", class_="oj-doc-ti")
    found = _TITLE_RE.match(" ".join(title.get_text(" ", strip=True).split())) if title else None
    if not found:
        return None
    try:
        return resolve(f"{found['type']} {found['ref']}")
    except UnresolvableReference:
        return None


def _drop_empty_interstitial(tree):
    """`interstitial` exists only where text splits a list, and `marker` only on annex items; elsewhere the key is left out."""
    if isinstance(tree, dict):
        if tree.get("interstitial") == []:
            del tree["interstitial"]
        if "marker" in tree and tree["marker"] is None:
            del tree["marker"]
        for value in tree.values():
            _drop_empty_interstitial(value)
    elif isinstance(tree, list):
        for value in tree:
            _drop_empty_interstitial(value)
    return tree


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
        "articles": _drop_empty_interstitial([asdict(a) for a in articles]),
        "annexes": _drop_empty_interstitial([asdict(a) for a in annexes]),
        "definitions": [asdict(d) for d in definitions],
    }


if __name__ == "__main__":
    html_path = sys.argv[1] if len(sys.argv) > 1 else "source_documents/mica.html"
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    data = to_json(html_path)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if out_path:
        write_text_atomic(out_path, text)
        print(f"wrote {out_path}")
    else:
        print(text)
