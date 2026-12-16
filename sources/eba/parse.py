"""EBA guideline PDF -> shared-schema dict. See scheme.py for the declarations."""

from dataclasses import asdict

from common.narrative import Narrative, split
from common.narrative_pdf import NarrativeBody, extract_body
from sources.eba.scheme import LAYOUT, SCHEME


def parse(pdf_path) -> tuple[NarrativeBody, Narrative]:
    body = extract_body(pdf_path, LAYOUT)
    return body, split(body, SCHEME)


def to_json(pdf_path) -> dict:
    """The parsed guideline plus the counted record of what extraction
    removed. PR B wraps this with the `document` block and writes it."""
    body, narrative = parse(pdf_path)
    return {
        "articles": [asdict(a) for a in narrative.articles],
        "extraction": {
            "excluded": dict(body.exclusions),
            "word_repairs": [list(r) for r in body.word_repairs],
            "headings": narrative.headings,
        },
    }
