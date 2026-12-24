"""The document record and the publisher-wide constants (licence etc.) the per-document modules share.

Kept apart from __init__ so a document module can import it without importing the registry it is part of.
"""

from dataclasses import dataclass

from common.guidance_tags import GuidanceTags

from common.narrative import NumberingScheme
from sources.fca_guidance.extract import FcaLayout

# https://www.fca.org.uk/legal, "Copyright notice" 3.2-3.5 (read 2026-11-21).
# 3.2.1: documents are "for personal use or for use within an individual firm
# or organisation"; 3.2.3: must not "be distributed, sold or otherwise
# circulated to third parties"; 3.3: "You must not reproduce or store any part
# of this site in any other website or include it in any public or private
# electronic retrieval system or service without our prior written permission."
LICENCE = {
    "holder": "Financial Conduct Authority",
    "terms": (
        "FCA copyright notice 3.2-3.3: documents are for personal use or use within an individual firm "
        "or organisation, must not be distributed, sold or circulated to third parties, and must not be "
        "stored in any public or private electronic retrieval system without the FCA's prior written permission."
    ),
    "terms_url": "https://www.fca.org.uk/legal",
    "attribution": "© The Financial Conduct Authority",
    # Not a grant by the FCA: the user fetches the PDFs and is responsible for the FCA's terms.
    "redistribution": "forbidden",
    "storage_basis": (
        "The user fetched this PDF from the FCA and is responsible for complying with the FCA's terms. "
        "No written permission from the FCA to redistribute it exists; do not pass this output to third parties "
        "without checking those terms."
    ),
}

@dataclass(frozen=True)
class GuidanceDocument:
    slug: str
    reference: str
    title: str
    doc_type: str  # a key of LEGAL_WEIGHT in export.py
    pdf_url: str
    landing_url: str
    published: str  # ISO date of THIS edition
    status: str
    status_as_of: str
    version: str
    # How many numbered paragraphs the region has, read off the PDF; checked
    # before anything is written, since a truncated body region is invisible to the gate.
    numbered_paragraphs: int
    layout: FcaLayout
    scheme: NumberingScheme
    supersedes: tuple = ()
    # ids this document was registered under before; each still resolves to it (see documents/__init__.resolve)
    former_slugs: tuple = ()
    # "month": the PDF prints a month and year only, and `published` carries the 1st as a placeholder
    # (the document block then says so). "day": a printed date.
    published_precision: str = "month"
    # where a date the PDF does not print was read (the landing page's "First published"), if it was
    published_source: str | None = None
    # the date the PDF says it was last updated (ISO), when the FCA re-issues a paper under the same reference; same precision as `published`
    updated: str | None = None
    # a consultation's closing date (ISO), when there is one; reported as lifecycle.responses_close
    responses_close: str | None = None
    # when the rules this document makes come into force, if it says (ISO), and what that covers
    applies_from: str | None = None
    applies_note: str | None = None
    # what the PDF contains outside the body region and is therefore NOT served
    not_modelled: tuple = ()
    # The printed headings of the body, as the PDF prints them, for a PDF with no outline and no contents page (a
    # letter): the sections check compares the parse against them. Read off the PDF by a person (and checked against
    # poppler by a test), never from the parser's own output. Empty = none declared.
    declared_sections: tuple[str, ...] = ()
    # Topic tags (common/guidance_tags.py); None until a person tags the document (see TAGGING.md).
    tags: GuidanceTags | None = None
