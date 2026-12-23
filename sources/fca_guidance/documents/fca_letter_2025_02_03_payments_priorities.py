"""fca-letter-2025-02-03-payments-priorities: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_letter_2025_02_03_payments_priorities
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-letter-2025-02-03-payments-priorities",
    reference="Portfolio letter 3 February 2025: payments priorities",
    title="Portfolio letter: FCA priorities for payments portfolio firms",
    doc_type="portfolio_letter",
    pdf_url="https://www.fca.org.uk/publication/correspondence/payments-portfolio-letter-2025.pdf",
    # the letter has no page of its own that could be opened (the guessed publications/correspondence pages return 404)
    landing_url="https://www.fca.org.uk/publication/correspondence/payments-portfolio-letter-2025.pdf",
    published="2025-02-03",
    published_precision="day",
    status="published",
    status_as_of="2026-12-23",
    version="Letter of 3 February 2025",
    numbered_paragraphs=0,
    layout=scheme_letter_2025_02_03_payments_priorities.LAYOUT,
    scheme=scheme_letter_2025_02_03_payments_priorities.SCHEME,
    not_modelled=(
        "the date and salutation on p1, the registered-office line at the foot of p1, and the sign-off on p6",
    ),
    # the letter has no outline and no contents page: its printed headings (bold, and underlined sub-headings)
    declared_sections=(
        "FCA priorities for payments portfolio firms",
        "Outcome 1: Effective competition and innovation to meet customers’ needs, characteristics and objectives",
        "Innovation",
        "Consumer Duty",
        "Outcome 2: Firms do not compromise financial system integrity",
        "Financial crime",
        "Operational resilience",
        "Outcome 3: Firms keep customers’ money safe",
        "Safeguarding",
        "Prudential risk",
        "Wind-down planning",
        "Governance, oversight and leadership to help achieve the outcomes",
        "Preparing for the future",
        "Next steps",
    ),
    tags=GuidanceTags(
        about='FCA portfolio letter of 3 February 2025 to the chief executives of payment and e-money institutions and registered account information providers setting out its priorities: competition and innovation, financial system integrity, and keeping customers\' money safe.',
        instruments=("uk-psrs-2017", "uk-emrs-2011"),
        firm_types=("payment-institution", "e-money-institution"),
        topics=("consumer-duty", "fraud", "operational-resilience", "safeguarding", "prudential", "governance"),
        source_note='Letter text: the opening, the three outcomes, "Governance, oversight and leadership" and "Preparing for the future".',
    ),
)

# the three outcomes numbered 1. to 3. at the top of p2 are served in one unit with the line that introduces them
LANDING = dict(declared_lists=("s-fca-priorities-for-payments-portfolio-firms.u6:1.",), declared_interior=("1.", "2.", "3."))

# the independent detector reads the wrapped lines of the letter's bullets (set in at the bullet's own indent, so level
# with a closing paragraph) as closing paragraphs: not closing paragraphs, wrapped bullet lines (pp 4-5); entries are
# compared on the first entry's length (20 characters)
UNSPLIT_CLOSING = [(4, "changes in its avail"), (4, "including reporting "), (5, "directors and other "),
                   (5, "for Open Banking. We"), (5, "revoking the payment")]
