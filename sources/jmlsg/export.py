"""PDF -> the JSON written under output/guidance/jmlsg/ (pure, no network, no clock)."""

import hashlib
from dataclasses import asdict
from pathlib import Path

from common import guidance_relations, guidance_tags
from common.narrative import split
from sources.jmlsg.documents import LICENCE, GuidanceDocument
from sources.jmlsg.extract import extract_body

# What the document is decides what it weighs. The PDF never says the guidance is HM Treasury approved
# (it says only that POCA and the Terrorism Act require courts to take approved guidance into account), so it is
# NOT "hmt_approved_guidance"; revisions it marks as awaiting approval are recorded under lifecycle.
LEGAL_WEIGHT = {"industry_guidance": "industry_guidance"}


def _awaiting(body) -> list:
    """Every note in the PDF that says a revision awaits HM Treasury approval, verbatim, with its page."""
    found = []
    for n, text in sorted(body.footnotes.items()):
        if "awaiting formal HMT approval" in text:
            found.append({"page": body.footnote_pages[n], "note": text})
    for page, notes in sorted(body.page_notes.items()):
        for text in notes:
            if "awaiting formal HMT approval" in text:
                found.append({"page": page, "note": text})
    return found


def _statements(body, doc) -> list:
    """The PDF's own words about HM Treasury approval, verbatim, with their page. A declared statement the body does
    not contain fails the run: the declaration and the PDF must agree."""
    found = []
    for start, end in doc.hmt_statements:
        i = next((k for k, ln in enumerate(body.lines) if ln.startswith(start)), None)
        j = next((k for k in range(i, len(body.lines)) if body.lines[k].endswith(end)), None) if i is not None else None
        if j is None:
            raise ValueError(f"declared HM Treasury statement {start!r} ... {end!r} not found in the body")
        found.append({"page": body.pages[i], "text": " ".join(body.lines[i:j + 1])})
    return found


def build(pdf_path, doc: GuidanceDocument, retrieved_at: str | None = None, meta: dict | None = None):
    pdf_bytes = Path(pdf_path).read_bytes()
    body = extract_body(pdf_path, doc.layout)
    narrative = split(body, doc.scheme)
    data = {
        "document": {
            "issuer": "JMLSG",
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
                **({"updated": doc.updated, "updated_precision": doc.published_precision} if doc.updated else {}),
                "hmt_approval": "stated_with_exclusions" if doc.hmt_statements else "not_stated",
                **({"hmt_approval_statements": _statements(body, doc), "hmt_approval_excludes": list(doc.hmt_excludes)}
                   if doc.hmt_statements else {}),
                **({"under_review": doc.under_review} if doc.under_review else {}),
                "awaiting_hmt_approval": _awaiting(body),
                "supersedes": [],
                "superseded_by": [],
            },
            "source_url": doc.pdf_url,
            "landing_url": doc.landing_url,
            "retrieved_at": retrieved_at,
            "acquisition": doc.manual_download,
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "text_sha256": hashlib.sha256(body.text.encode("utf-8")).hexdigest(),
            "licence": dict(LICENCE),
        },
        "articles": [asdict(a) for a in narrative.articles],
        "footnotes": {str(n): t for n, t in sorted(body.footnotes.items())},
        "footnote_numbers": {str(n): {"printed": body.footnote_printed[n], "page": body.footnote_pages[n]}
                             for n in sorted(body.footnotes)},
        "margin_notes": {k: v for k, v in body.margin_notes.items()},
        "notes": {str(p): t for p, t in sorted(body.page_notes.items())},
        "extraction": {
            "excluded": dict(body.exclusions),
            "word_repairs": [list(r) for r in body.word_repairs],
            "headings": narrative.headings,
            "table_pages": list(body.table_pages),
            "region": {
                "first_page": doc.layout.first_page,
                "last_page": doc.layout.last_page,
                "not_modelled": list(doc.not_modelled),
            },
        },
    }
    return data, body
