"""fca-fg24-6: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg24_6
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg24-6",
    reference="FG24/6",
    title="FG24/6: Guidance for firms that enables a risk-based approach to payments",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg24-6.pdf",
    landing_url="https://www.fca.org.uk/publications/finalised-guidance/fg24-6-guidance-firms-enables-risk-based-approach-payments",
    # the PDF prints "22 November 2024"; the landing page says "First published: 22/11/2024" (read 2026-11-21)
    published="2024-11-22",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/finalised-guidance/fg24-6-guidance-firms-enables-risk-based-approach-payments",
    status="in_force",
    status_as_of="2026-11-21",
    version="22 November 2024",
    numbered_paragraphs=85,
    layout=scheme_fg24_6.LAYOUT,
    scheme=scheme_fg24_6.SCHEME,
    not_modelled=(
        "the cover block at the top of page 1 (document type, title, reference and date): five lines",
    ),
    tags=GuidanceTags(
        about='Guidance for payment service providers on delaying outbound authorised push payments where they reasonably suspect fraud.',
        instruments=('uk-psrs-2017',),
        firm_types=('payment-institution', 'e-money-institution', 'bank'),
        topics=('fraud', 'conduct-of-business'),
        source_note='Ch 1 Summary (Payment Services (Amendment) Regulations 2024, delaying outbound APP payments on suspected fraud).',
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(declared_lists=("no served unit:Q1:",))
