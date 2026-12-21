"""The FCA Glossary as `define` entries. No I/O.

`/get_latest_glossary` (no body; its `filter_by` parameter 500s) returns every
defined term: `TermId` ("G430"), `Term`, and `GlossaryHtml`, in which the
terms a definition uses are `<a class="autodeftext" href="/glossary/G156">`
links. An entry has the shape the other sources' `definitions()` use
(`term`, `aliases`, `text`, `citation_id`) plus `term_id`, `uses` (the terms
it links to, resolved to their names) and `links` (cross-references to Handbook
provisions and external pages).

Nothing is dropped: a link to a TermId the Glossary does not hold stays in
`uses` with `term` None, and is counted by `unresolved_links`.
"""

import hashlib
import json

from bs4 import BeautifulSoup

from sources.fca.units import collapse, link_of

GLOSSARY_ID = "glossary"


def entry_hash(raw: dict) -> str:
    body = {k: v for k, v in raw.items() if k != "Id"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def definitions(raw_terms: list[dict]) -> list[dict]:
    names = {t["TermId"]: collapse(t["Term"]) for t in raw_terms}
    out = []
    for raw in raw_terms:
        soup = BeautifulSoup(raw.get("GlossaryHtml") or "", "html.parser")
        uses, links, seen = [], [], set()
        for anchor in soup.find_all("a"):
            link = link_of(anchor)
            if link is None:
                continue
            if link["kind"] == "glossary":
                if link["term_id"] not in seen:
                    seen.add(link["term_id"])
                    uses.append({"term_id": link["term_id"], "term": names.get(link["term_id"])})
            elif link not in links:
                links.append(link)
        out.append({
            "term": collapse(raw["Term"]),
            "aliases": [],
            "text": collapse(soup.get_text(" ")),
            "citation_id": f"term-{raw['TermId']}",
            "term_id": raw["TermId"],
            "uses": uses,
            "links": links,
            "content_hash": entry_hash(raw),
        })
    return out


def unresolved_links(entries: list[dict]) -> list[tuple[str, str]]:
    return [(e["term_id"], u["term_id"]) for e in entries for u in e["uses"] if u["term"] is None]
