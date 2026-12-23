"""PDF -> the JSON written under output/guidance/eba/ (pure, no network, no clock)."""

import hashlib
import re
from dataclasses import asdict
from pathlib import Path

from common import guidance_relations, guidance_tags
from common.narrative import split
from common.narrative_pdf import extract_body
from sources.eba.documents import LICENCE, GuidanceDocument, amendments_of


_TARGET = re.compile(r"\bGuidelines?\s+(\d+)\.(\d+)(?:\s+(to|and)\s+(?:Guidelines?\s+)?(?:(\d+)\.)?(\d+))?")
_PARA = re.compile(r"\bparagraph\s+(\d+)\b", re.I)


def amendment_targets(articles) -> list[str]:
    """The paragraph ids an amending document's instructions name ("In Guideline 4.60, point a) is
    replaced", "Guidelines 9.20 to 9.23 are deleted", "In paragraph 12, ..."), read from the lead-in
    of each instruction (the text before its first quotation). A new Guideline ("Guideline 21 is
    inserted") names no existing unit. Granularity is the paragraph: its points travel with it."""
    out: list[str] = []
    for article in articles:
        for p in article["paragraphs"]:
            if not (p.get("number") or "").isdigit() or int(p["number"]) < 7:
                continue  # the instructions are the numbered paragraphs of chapter 4, from 7
            lead = re.split(r"[‘']", p["text"], maxsplit=1)[0]
            for m in _TARGET.finditer(lead):
                g, n, link, g2, n2 = m.groups()
                out.append(f"p{g}.{n}")
                if link == "to" and n2:
                    out.extend(f"p{g2 or g}.{i}" for i in range(int(n) + 1, int(n2) + 1))
                elif link == "and" and n2:
                    out.append(f"p{g2 or g}.{n2}")
            for m in _PARA.finditer(lead):
                out.append(f"p{m.group(1)}")
    return sorted(set(out), key=lambda i: [int(x) for x in re.findall(r"\d+", i)])


def build(pdf_path, doc: GuidanceDocument, retrieved_at: str | None = None):
    """Return (data, body). `retrieved_at` comes from the fetch's meta file;
    it is None for a PDF that was placed by hand (e.g. a test fixture), never
    the current time, so rebuilding from the same inputs is byte-identical."""
    pdf_bytes = Path(pdf_path).read_bytes()
    body = extract_body(pdf_path, doc.layout)
    narrative = split(body, doc.scheme)
    articles = [asdict(a) for a in narrative.articles]
    data = {
        "document": {
            "issuer": "EBA",
            "reference": doc.reference,
            "title": doc.title,
            "doc_type": "guideline",
            "legal_weight": "comply_or_explain",
            "language": "en",
            "tags": guidance_tags.as_block(doc.tags),
            **guidance_relations.document_keys(doc.slug),
            "version": doc.version,
            "lifecycle": {
                "status": doc.status,
                "status_as_of": doc.status_as_of,
                "published": doc.published,
                **({"published_basis": doc.published_basis} if doc.published_basis else {}),
                "applies_from": doc.applies_from,
                "compliance_deadline": doc.compliance_deadline,
                "supersedes": list(doc.supersedes),
                "superseded_by": list(doc.superseded_by),
                "amends": list(doc.amends),
                "amends_targets": {ref: amendment_targets(articles) for ref in doc.amends},
                "amended_by": [
                    {"reference": r, "state": st, "applies_from": a, **({"note": note[0]} if note else {})}
                    for r, st, a, *note in amendments_of(doc)
                ],
            },
            "source_url": doc.pdf_url,
            "landing_url": doc.landing_url,
            "retrieved_at": retrieved_at,
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "text_sha256": hashlib.sha256(body.text.encode("utf-8")).hexdigest(),
            "licence": dict(LICENCE),
        },
        "articles": articles,
        "extraction": {
            "excluded": dict(body.exclusions),
            "word_repairs": [list(r) for r in body.word_repairs],
            "headings": narrative.headings,
            **({"wrapped_hyphens": body.wrapped_hyphens} if body.wrapped_hyphens is not None else {}),
            **({"drawn_markers": body.drawn} if getattr(body, "drawn", None) else {}),
        },
    }
    return data, body
