"""fca-rp-2026-payments: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_rp_2026_payments
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-rp-2026-payments",
    reference="Regulatory Priorities: Payments March 2026",
    title="Regulatory Priorities: Payments",
    doc_type="priorities_report",
    pdf_url="https://www.fca.org.uk/publication/regulatory-priorities/payments-report.pdf",
    landing_url="https://www.fca.org.uk/publication/regulatory-priorities/payments-report.pdf",
    # the cover prints "March 2026"; no day is printed anywhere
    published="2026-03-01",
    status="published",
    status_as_of="2026-12-23",
    version="March 2026",
    numbered_paragraphs=0,
    layout=scheme_rp_2026_payments.LAYOUT,
    scheme=scheme_rp_2026_payments.SCHEME,
    not_modelled=(
        "cover (p1), contents (p2) and back cover (p14)",
    ),
    tags=GuidanceTags(
        about='FCA report of March 2026 setting out its priorities for firms authorised or registered under the Payment Services Regulations 2017 and the Electronic Money Regulations 2011, replacing its portfolio letters.',
        instruments=("uk-psrs-2017", "uk-emrs-2011"),
        firm_types=("payment-institution", "e-money-institution"),
        topics=("consumer-duty", "fraud", "aml", "operational-resilience", "safeguarding", "incident-reporting"),
        source_note='Title, contents, executive summary and the four priority pages.',
    ),
)

# the contents page words the four priority titles without the "Our priorities:" kicker that the page prints above each
SECTION_VARIANTS = {
    "Preparing for the future to support effective competition, innovation and growth":
        "Our priorities: Preparing for the future to support effective competition, innovation and growth",
    "Ensuring firms implement the Consumer Duty effectively":
        "Our priorities: Ensuring firms implement the Consumer Duty effectively",
    "Protecting financial system integrity": "Our priorities: Protecting financial system integrity",
    "Keeping customers’ money safe": "Our priorities: Keeping customers’ money safe",
}

# the statistic boxes on pp 6 and 8 are served whole after their page's text, while poppler -layout prints each line of
# the box beside a line of the text (the pages are declared in block_order_pages)
LANDING = dict(tables=(("Over 16", "per month."), ("Total customer", "2024 to 2025.")))

# the first top-level section is the Foreword: front matter by title (sections._BOUNDARY)
KNOWN_BLIND = {"drop first": "the first top-level section is the Foreword: front matter by title (_BOUNDARY)"}
