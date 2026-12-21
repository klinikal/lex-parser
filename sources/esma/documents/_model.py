"""The document record and the publisher-wide constants (licence etc.) the per-document modules share.

Kept apart from __init__ so a document module can import it without importing the registry it is part of.
"""

from dataclasses import dataclass

from common.guidance_tags import GuidanceTags

from common.narrative import NumberingScheme
from common.narrative_pdf import PdfLayout

# ESMA legal notice, https://www.esma.europa.eu/about-esma/legal-notice-and-data-protection
# (read 2026-11-21), copyright notice, quoted in `terms`; the disclaimer is
# REQUIRED on transformed material that is republished (condition 2 there).
DISCLAIMER = (
    "This document has been drafted using material downloaded from ESMA’s website. "
    "ESMA does not endorse this publication and in no way is liable for copyright or other "
    "intellectual property rights infringements nor for any damages caused to third parties "
    "through this publication."
)
LICENCE = {
    "holder": "European Securities and Markets Authority",
    "terms": (
        "Reproduction of all information on this site (ESMA Library) is authorised except as otherwise "
        "stated, provided the source is acknowledged and: [...] if the original material is transformed by "
        "the user (e.g. by making a summary of it or by translating it) and republished, this must be stated "
        "explicitly through the following disclaimer: ‘This document has been drafted using material "
        "downloaded from ESMA’s website’ [...] ESMA does not endorse this publication and in no way is liable "
        "for copyright or other intellectual property rights infringements nor for any damages caused to third "
        "parties through this publication’."
    ),
    "terms_url": "https://www.esma.europa.eu/about-esma/legal-notice-and-data-protection",
    "attribution": "© European Securities and Markets Authority",
    "disclaimer": DISCLAIMER,
}

@dataclass(frozen=True)
class GuidanceDocument:
    slug: str
    reference: str
    title: str
    pdf_url: str
    landing_url: str
    published: str  # ISO date
    applies_from: str  # ISO date
    compliance_deadline: str | None  # ISO date: competent authorities notify ESMA by then (None: no notification)
    status: str  # "in_force"
    status_as_of: str  # ISO date this status was last checked by a person
    version: str
    supersedes: tuple[str, ...]
    # How applies_from and compliance_deadline were established: "stated" if the
    # document or ESMA's page gives the date, else "inferred" with the reasoning.
    dates_basis: str
    numbered_paragraphs: int
    layout: PdfLayout
    scheme: NumberingScheme
    # What kind of document it is and how binding: a guideline is comply-or-explain; an opinion
    # to national authorities is a supervisory-convergence tool, not subject to that mechanism.
    doc_type: str = "guideline"
    # Table blocks poppler reads column by column, which the served text (row by row) cannot match in order:
    # (first words, last words, has_footnotes) of each. They are compared as a bag of the same words, both in the
    # committed test and in scripts/ingest_guidance.py, so the two cannot disagree. Read off the PDF by a person.
    poppler_table_blocks: tuple = ()
    legal_weight: str = "comply_or_explain"
    # Topic tags (common/guidance_tags.py); None until a person tags the document (see TAGGING.md).
    tags: GuidanceTags | None = None
