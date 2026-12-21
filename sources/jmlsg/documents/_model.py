"""The document record and the publisher-wide constants (licence etc.) the per-document modules share.

Kept apart from __init__ so a document module can import it without importing the registry it is part of.
"""

from dataclasses import dataclass

from common.guidance_tags import GuidanceTags

from common.narrative import NumberingScheme

# https://www.jmlsg.org.uk/disclaimers/ (disclaimer bars reproduction and derivative works
# without consent). The user fetches the PDFs and is responsible for JMLSG's terms; no consent from JMLSG exists.
LICENCE = {
    "holder": "Joint Money Laundering Steering Group",
    "terms": (
        "JMLSG disclaimer: the Guidance may not be reproduced, and no derivative works made, without "
        "JMLSG's consent, beyond personal or internal business use."
    ),
    "terms_url": "https://www.jmlsg.org.uk/disclaimers/",
    "attribution": "© Joint Money Laundering Steering Group",
    "redistribution": "forbidden",
    "storage_basis": (
        "The user fetched this PDF from JMLSG and is responsible for complying with JMLSG's terms. "
        "No consent from JMLSG to reproduce it or make derivative works exists; obtain consent before "
        "passing this output to third parties."
    ),
}

@dataclass(frozen=True)
class GuidanceDocument:
    slug: str
    reference: str  # "JMLSG Part I"
    part: str  # "I" | "II"
    title: str
    pdf_url: str
    landing_url: str
    # The edition label exactly as the publisher prints it on the current-guidance page.
    version: str
    layout: object
    scheme: NumberingScheme
    # How many numbered paragraphs the region has, read off the PDF; checked before anything is written.
    numbered_paragraphs: int
    published: str  # ISO date; the PDF prints a month and year, so the 1st stands in (published_precision)
    # What the PDF itself says about HM Treasury approval, read, not inferred. `hmt_approval` is "not_stated" when the
    # PDF never says the guidance is approved; `awaiting_hmt_approval` is every revision it marks as awaiting approval.
    status: str = "in_force"
    status_as_of: str = "2026-11-22"
    doc_type: str = "industry_guidance"
    published_precision: str = "month"
    manual_download: str = "downloaded manually by the repo owner, 2026-11-22; the site blocks automated fetch"
    not_modelled: tuple = ()
    # the date of the last update the PDF's own cover records, when it records one (precision: month)
    updated: str | None = None
    # a note that the guidance is in force but under review (recorded in the lifecycle), when the publisher says so
    under_review: str | None = None
    # What the PDF itself says about HM Treasury approval: (first words, last words) of each statement, quoted verbatim
    # into the lifecycle, and the sections it says do NOT carry it. Empty = the PDF says nothing: hmt_approval not_stated.
    hmt_statements: tuple = ()
    hmt_excludes: tuple = ()
    # Topic tags (common/guidance_tags.py); None until a person tags the document (see TAGGING.md).
    tags: GuidanceTags | None = None

LANDING = "https://www.jmlsg.org.uk/guidance/current-guidance/"
