"""PDF -> the JSON written under output/guidance/esma/ (pure, no network, no clock)."""

import hashlib
from dataclasses import asdict
from pathlib import Path

from common import guidance_relations, guidance_tags
from common.narrative import split
from common.narrative_pdf import extract_body
from sources.esma.documents import LICENCE, GuidanceDocument


def build(pdf_path, doc: GuidanceDocument, retrieved_at: str | None = None):
    """Return (data, body). Same contract as sources.eba.export.build, plus the
    table record and the glossary built from definition-table rows."""
    pdf_bytes = Path(pdf_path).read_bytes()
    body = extract_body(pdf_path, doc.layout)
    narrative = split(body, doc.scheme)
    numbers = {a.id: a.number or a.title for a in narrative.articles}
    tables: dict[tuple[str, int], list[str]] = {}
    for r in narrative.rows:
        tables.setdefault((r.article_id, r.table), []).append(r.paragraph_id)
    data = {
        "document": {
            "issuer": "ESMA",
            "reference": doc.reference,
            "title": doc.title,
            "doc_type": doc.doc_type,
            "legal_weight": doc.legal_weight,
            "language": "en",
            "tags": guidance_tags.as_block(doc.tags),
            **guidance_relations.document_keys(doc.slug),
            "version": doc.version,
            "lifecycle": {
                "status": doc.status,
                "status_as_of": doc.status_as_of,
                "published": doc.published,
                "applies_from": doc.applies_from,
                "compliance_deadline": doc.compliance_deadline,
                "dates_basis": doc.dates_basis,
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
        "definitions": [
            {"term": r.cells[0], "text": r.cells[1], "citation_id": r.paragraph_id}
            for r in narrative.rows
            if doc.scheme.tables.get(numbers[r.article_id]) == "definition" and len(r.cells) == 2
        ],
        "extraction": {
            "excluded": dict(body.exclusions),
            "word_repairs": [list(r) for r in body.word_repairs],
            "headings": narrative.headings,
            "tables": [{"article": a, "table": t, "rows": ids} for (a, t), ids in tables.items()],
        },
    }
    return data, body
