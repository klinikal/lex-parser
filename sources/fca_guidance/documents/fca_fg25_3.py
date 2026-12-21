"""fca-fg25-3: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg25_3
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg25-3",
    reference="FG25/3",
    title="FG25/3: The treatment of politically exposed persons for anti-money laundering purposes",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg25-3.pdf",
    landing_url="https://www.fca.org.uk/publications/finalised-guidance/fg25-3-treatment-politically-exposed-persons",
    # the PDF prints "07/07/2025 (Revised version published 15/07/2025 to add a bullet point ...)"; the page says
    # "First published: 07/07/2025", "Last updated: 16/07/2025" (read 2026-11-22). The PDF served is the revised one.
    published="2025-07-07",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/finalised-guidance/fg25-3-treatment-politically-exposed-persons",
    status="in_force",
    status_as_of="2026-11-22",
    version="Revised version, 15 July 2025",
    numbered_paragraphs=37,
    layout=scheme_fg25_3.LAYOUT,
    scheme=scheme_fg25_3.SCHEME,
    not_modelled=(
        "the cover block at the top of page 1 (document type, title, dates and the note on the revision): six lines",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how firms treat politically exposed persons (PEPs) for enhanced customer due diligence under the MLRs 2017.',
        instruments=("uk-mlrs-2017",),
        firm_types=("all-regulated-firms",),
        topics=("aml", "customer-due-diligence"),
        source_note="Ch 1 Summary and 'Who should be treated as a PEP' section.",
    ),
)
