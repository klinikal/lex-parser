"""fca-letter-2024-10-07-app-fraud: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_letter_2024_10_07_app_fraud
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-letter-2024-10-07-app-fraud",
    reference="Dear CEO letter 7 October 2024: APP fraud reimbursement",
    title="Dear CEO letter: (Payment and e-money institutions) Expectations on APP fraud reimbursement",
    doc_type="dear_ceo_letter",
    pdf_url="https://www.fca.org.uk/publication/correspondence/dear-ceo-letter-expectations-app-fraud-reimbursement-payment-emoney-institutions.pdf",
    # the letter has no page of its own that could be opened (the guessed publications/correspondence pages return 404)
    landing_url="https://www.fca.org.uk/publication/correspondence/dear-ceo-letter-expectations-app-fraud-reimbursement-payment-emoney-institutions.pdf",
    published="2024-10-07",
    published_precision="day",
    status="published",
    status_as_of="2026-12-23",
    version="Letter of 7 October 2024",
    numbered_paragraphs=0,
    layout=scheme_letter_2024_10_07_app_fraud.LAYOUT,
    scheme=scheme_letter_2024_10_07_app_fraud.SCHEME,
    not_modelled=(
        "the date line, the salutation and the sign-off (the closing and the signatory's title) on pp 1 and 5",
    ),
    # the letter has no outline and no contents page: its printed headings (bold, and italic under "Our expectations")
    declared_sections=(
        "ACTION REQUIRED: FCA EXPECTATIONS ON AUTHORISED PUSH PAYMENTS (APP) FRAUD REIMBURSEMENT",
        "Background",
        "Our expectations",
        "Anti-fraud systems and controls",
        "Capital and liquidity",
        "Consumer Duty",
        "Information",
        "‘On us’ APP fraud reimbursement",
        "What you can expect from us",
        "How to communicate with us",
    ),
    tags=GuidanceTags(
        about='FCA letter of 7 October 2024 to the chief executives of payment and e-money institutions on its expectations as the PSR APP fraud reimbursement rules start.',
        instruments=("uk-psrs-2017",),
        firm_types=("payment-institution", "e-money-institution"),
        topics=("fraud", "consumer-duty", "prudential"),
        source_note='Letter text: the opening, "Our expectations" (anti-fraud controls, capital and liquidity, Consumer Duty) and the salutation.',
    ),
)

# its one bullet list (three points under "In particular, PSPs should:") is the last text of its section: no closing paragraph follows
NO_CLOSING_AFTER_LIST = True
