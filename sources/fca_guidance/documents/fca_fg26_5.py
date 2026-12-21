"""fca-fg26-5: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_5
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-5",
    reference="FG26/5",
    title="FG26/5: Application of the Consumer Duty to Cryptoasset Firms",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-5.pdf",
    # no publication page of its own; this FCA page hosts the PDF ("FG26/5: Guidance on the Application of the
    # Consumer Duty to Cryptoasset Firms", linking fg26-5.pdf)
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF's cover prints "Published: 30 June 2026"; the hosting page says "Published: 30/06/2026" (read 2026-11-22)
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The guidance is for firms carrying on the regulated cryptoasset activities, which start on 25 October "
                 "2027 (the hosting page: 'The full scope of regulated activities under the regime will expand from "
                 "25 October 2027'). Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="30 June 2026",
    numbered_paragraphs=85,
    layout=scheme_fg26_5.LAYOUT,
    scheme=scheme_fg26_5.SCHEME,
    not_modelled=(
        "the cover block at the top of page 1 (document type, title, reference and date): five lines",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how cryptoasset firms apply the Consumer Duty to retail customers.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=('cryptoasset-firm',),
        topics=('consumer-duty', 'conduct-of-business'),
        source_note='Ch 1 Summary and ch 2 Scope of the Guidance.',
    ),
)
