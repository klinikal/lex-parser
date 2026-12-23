"""PDF -> the JSON written under output/guidance/fca/ (pure, no network, no clock)."""

import hashlib
from dataclasses import asdict
from pathlib import Path

from common import guidance_relations, guidance_tags
from common.narrative import split
from sources.fca_guidance.documents import LICENCE, GuidanceDocument
from sources.fca_guidance.extract import extract_body


# What the document is decides what it weighs. A consultation paper is a PROPOSAL: it is not guidance
# in force, whatever its text says "should". A letter or a priorities report states the FCA's expectations of a
# market without consultation: it makes no rule, and is not issued as guidance.
LEGAL_WEIGHT = {
    "finalised_guidance": "non_binding_guidance",
    "guide": "non_binding_guidance",
    "consultation_paper": "proposal",
    "guidance_consultation": "proposal",
    "policy_statement": "policy_statement",
    "dear_ceo_letter": "non_binding",
    "portfolio_letter": "non_binding",
    "priorities_report": "non_binding",
}


FIGURE_NOTE = "Diagram not reproduced here; description written by lex-parser, not the FCA. See the PDF."


def _unit_text(node: dict) -> str:
    """Every word a numbered paragraph serves, its points and closing text included, on one line."""
    parts = [node.get("text", ""), node.get("trailing_text", "")]
    for child in (node.get("points") or []) + (node.get("sub_points") or []):
        parts.append(_unit_text(child))
    return " ".join(" ".join(parts).split())


def figure_holders(articles: list[dict], key: str) -> list[dict]:
    """The units that serve `key`: the numbered paragraphs whose text holds it or, when no paragraph does, the articles whose
    heading does (a caption set as a heading): the first paragraph under that heading, which is where the diagram's own
    text was served, else the heading's article itself."""
    paragraphs = [p for a in articles for p in a["paragraphs"] if key in _unit_text(p)]
    if paragraphs:
        return paragraphs
    return [(a["paragraphs"] or [a])[0] for a in articles if key in " ".join((a.get("title") or "").split())]


def attach_figures(articles: list[dict], doc: GuidanceDocument) -> None:
    """Give the paragraph that holds a declared figure's caption (or its anchor words) a `figures` entry; a caption that is
    a heading goes on that heading's article. Only a key found in exactly one unit is attached: the gate (check_guidance_document) reports a declared figure
    that is not found, or found twice, so nothing is placed by guesswork. The description is our own words and goes
    in this entry only, never in a `text`."""
    for fig in doc.layout.figures:
        key = " ".join((fig.anchor or fig.caption).split())
        holders = figure_holders(articles, key)
        if len(holders) != 1:
            continue
        holders[0].setdefault("figures", []).append({
            "caption": fig.caption,
            "pdf_page": fig.page,
            "reproduced": False,
            "description": fig.description,
            "note": FIGURE_NOTE,
            "source_url": f"{doc.pdf_url}#page={fig.page}",
        })


def build(pdf_path, doc: GuidanceDocument, retrieved_at: str | None = None):
    """Return (data, body). `retrieved_at` comes from the fetch's meta file;
    it is None for a PDF that was placed by hand (e.g. a test fixture), never
    the current time, so rebuilding from the same inputs is byte-identical."""
    pdf_bytes = Path(pdf_path).read_bytes()
    body = extract_body(pdf_path, doc.layout)
    narrative = split(body, doc.scheme)
    articles = [asdict(a) for a in narrative.articles]
    attach_figures(articles, doc)
    data = {
        "document": {
            "issuer": "FCA",
            "reference": doc.reference,
            "title": doc.title,
            "doc_type": doc.doc_type,
            "legal_weight": LEGAL_WEIGHT[doc.doc_type],
            "language": "en",
            "tags": guidance_tags.as_block(doc.tags),
            **guidance_relations.document_keys(doc.slug),
            "version": doc.version,
            "lifecycle": {
                "status": doc.status,
                "status_as_of": doc.status_as_of,
                "published": doc.published,
                "published_precision": doc.published_precision,
                **({"published_source": doc.published_source} if doc.published_source else {}),
                **({"updated": doc.updated, "updated_precision": doc.published_precision} if doc.updated else {}),
                **({"responses_close": doc.responses_close} if doc.responses_close else {}),
                **({"applies_from": doc.applies_from, "applies_note": doc.applies_note} if doc.applies_from else {}),
                "supersedes": list(doc.supersedes),
                "superseded_by": [],
            },
            "source_url": doc.pdf_url,
            "landing_url": doc.landing_url,
            "retrieved_at": retrieved_at,
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "text_sha256": hashlib.sha256(body.text.encode("utf-8")).hexdigest(),
            "licence": dict(LICENCE),
        },
        "articles": articles,
        "footnotes": {str(n): t for n, t in sorted(body.footnotes.items())},
        "extraction": {
            "excluded": dict(body.exclusions),
            "word_repairs": [list(r) for r in body.word_repairs],
            "headings": narrative.headings,
            # headings read by a rule that declares how many there are (HeadingRule.expected): what the scheme
            # declares and how many were read, asserted by the gate; absent when no rule declares one
            **({"declared_headings": [
                {"rule": r.noun or r.pattern, "expected": r.expected, "read": n}
                for r, n in zip(doc.scheme.headings, narrative.rule_hits) if r.expected is not None]}
               if any(r.expected is not None for r in doc.scheme.headings) else {}),
            # pages whose tables were re-read by row; cell order there is approximate
            "table_pages": list(body.table_pages),
            "region": {
                "first_page": doc.layout.first_page,
                "last_page": doc.layout.last_page,
                "not_modelled": list(doc.not_modelled),
            },
        },
    }
    return data, body
