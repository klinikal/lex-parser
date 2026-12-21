"""The document record and the publisher-wide constants (licence etc.) the per-document modules share.

Kept apart from __init__ so a document module can import it without importing the registry it is part of.
"""

from dataclasses import dataclass

from common.guidance_tags import GuidanceTags

from common.narrative import NumberingScheme
from common.narrative_pdf import PdfLayout

# EBA legal notice, https://www.eba.europa.eu/legal-notice (read 2026-11-21):
# quoted verbatim in `terms` below.
LICENCE = {
    "holder": "European Banking Authority",
    "terms": (
        "Reproduction of all EBA material on this site is authorised, provided the source is "
        "acknowledged, save where otherwise stated."
    ),
    "terms_url": "https://www.eba.europa.eu/legal-notice",
    "attribution": "© European Banking Authority",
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
    compliance_deadline: str | None  # ISO date: competent authorities notify the EBA by then (para 3)
    status: str  # "in_force"
    status_as_of: str  # ISO date this status was last checked by a person
    version: str
    # How many numbered paragraphs the document has, read off the PDF. Checked
    # before anything is written: a wrong page range (a truncated body region)
    # is invisible to the gate, which only compares units with the body it was given.
    numbered_paragraphs: int
    layout: PdfLayout
    scheme: NumberingScheme
    # References of the documents that replace this one (the registry is where a person
    # records it; nothing infers it). Empty while the document is in force.
    superseded_by: tuple[str, ...] = ()
    # References this document AMENDS without replacing it (an amending guideline). It states
    # changes to another document; it is never merged into it.
    amends: tuple[str, ...] = ()
    # References this document REPLACES (the back-link of `superseded_by`).
    supersedes: tuple[str, ...] = ()
    # Amending documents the text served ALREADY carries, as (reference, "incorporated", applies_from), for
    # those with no registry entry of their own. Do not hand-list what is not in the text: that is derived
    # from the registry's `amends` (see amendments_of), so the two cannot disagree.
    # An optional fourth element is a note on the entry's date (what the PDF prints and what else is known).
    amended_by: tuple[tuple[str, ...], ...] = ()
    # What `published` is when it is not the date the guideline was first published (a consolidated version's date).
    published_basis: str | None = None
    # The printed headings of the body, as the PDF prints them (number and title), for a PDF with no outline and
    # no contents page for its body: the sections check compares the parse against them. Read off the PDF by a
    # person (and checked against poppler by a test), never from the parser's own output. Empty = none declared.
    declared_sections: tuple[str, ...] = ()
    # Topic tags (common/guidance_tags.py); None until a person tags the document (see TAGGING.md).
    tags: GuidanceTags | None = None
