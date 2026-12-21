"""PDF -> the JSON written under output/guidance/fca/ (pure, no network, no clock)."""

import hashlib
from dataclasses import asdict
from pathlib import Path

from common import guidance_tags
from common.narrative import split
from sources.fca_guidance.documents import LICENCE, GuidanceDocument
from sources.fca_guidance.extract import extract_body


# What the document is decides what it weighs. A consultation paper is a PROPOSAL: it is not guidance
# in force, whatever its text says "should".
LEGAL_WEIGHT = {
    "finalised_guidance": "non_binding_guidance",
    "guide": "non_binding_guidance",
    "consultation_paper": "proposal",
    "policy_statement": "policy_statement",
}


def build(pdf_path, doc: GuidanceDocument, retrieved_at: str | None = None):
    """Return (data, body). `retrieved_at` comes from the fetch's meta file;
    it is None for a PDF that was placed by hand (e.g. a test fixture), never
    the current time, so rebuilding from the same inputs is byte-identical."""
    pdf_bytes = Path(pdf_path).read_bytes()
    body = extract_body(pdf_path, doc.layout)
    narrative = split(body, doc.scheme)
    data = {
        "document": {
            "issuer": "FCA",
            "reference": doc.reference,
            "title": doc.title,
            "doc_type": doc.doc_type,
            "legal_weight": LEGAL_WEIGHT[doc.doc_type],
            "language": "en",
            "tags": guidance_tags.as_block(doc.tags),
            "version": doc.version,
            "lifecycle": {
                "status": doc.status,
                "status_as_of": doc.status_as_of,
                "published": doc.published,
                "published_precision": doc.published_precision,
                **({"published_source": doc.published_source} if doc.published_source else {}),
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
        "articles": [asdict(a) for a in narrative.articles],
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
