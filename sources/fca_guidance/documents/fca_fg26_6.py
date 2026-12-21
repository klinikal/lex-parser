"""fca-fg26-6: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_6
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-6",
    reference="FG26/6",
    title="FG26/6: Guidance on Cryptoasset Operational Resilience",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-6.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF's cover prints "Published: 30 June 2026"
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The guidance is for firms carrying on the regulated cryptoasset activities, which start on 25 October "
                 "2027. Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="30 June 2026",
    numbered_paragraphs=56,
    layout=scheme_fg26_6.LAYOUT,
    scheme=scheme_fg26_6.SCHEME,
    not_modelled=(
        "the cover block at the top of page 1 (document type, title, reference and date): five lines",
    ),
    tags=GuidanceTags(
        about='FCA guidance on operational resilience for cryptoasset firms, including DLT-specific risks and example firms.',
        instruments=("uk-cryptoassets-regs-2026", "fca-sysc"),
        firm_types=("cryptoasset-firm",),
        topics=("operational-resilience", "outsourcing", "ict-risk"),
        source_note='Ch 1 (SYSC 15A operational resilience and SYSC 8 outsourcing for cryptoasset firms) and ch 2 risks.',
    ),
)
