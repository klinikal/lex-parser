"""esma75453128700-1323: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1323
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75453128700-1323",
    reference="ESMA75453128700-1323",
    title=(
        "Guidelines on the conditions and criteria for the qualification of crypto-assets "
        "as financial instruments"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-03/"
        "ESMA75453128700-1323_Guidelines_on_the_conditions_and_criteria_for_the_qualification_of_CAs_as_FIs.pdf"
    ),
    landing_url=(
        "https://www.esma.europa.eu/document/"
        "guidelines-conditions-and-criteria-qualification-crypto-assets-financial-instruments"
    ),
    published="2025-03-19",  # cover date, and ESMA's MiCA Level 2 and 3 table
    # ASSUMPTION: para 3, "60 calendar days from the date of publication ... in all official EU
    # languages"; ESMA's MiCA Level 2 and 3 table (ESMA75-113276571-1510) publishes the guidelines on
    # 19 March 2025 (translations undated), i.e. 18 May 2025 if the same day. The Finnish FIN-FSA says 19 May. Verify before ship.
    applies_from="2025-05-18",
    # ASSUMPTION: paras 8-9, two months from publication in all languages. Verify before ship.
    compliance_deadline="2025-05-19",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 19 March 2025",
    supersedes=(),
    dates_basis=(
        "inferred: para 3 (60 calendar days) and paras 8-9 (two months) run from publication in all "
        "EU official languages. ESMA's MiCA Level 2 and 3 table (ESMA75-113276571-1510) says the "
        "guidelines were published on 19 March 2025 and that translations have been published, without "
        "a date for them; both dates here assume the same day. The Finnish FIN-FSA gives 19 May 2025 as "
        "the application date"
    ),
    numbered_paragraphs=76,
    layout=scheme_1323.LAYOUT,
    scheme=scheme_1323.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on when a crypto-asset counts as a financial instrument (MiCA vs MiFID II); for regulators and crypto and investment firms.',
        instruments=('eu-mica', 'eu-mifid2'),
        firm_types=('cryptoasset-firm', 'investment-firm', 'competent-authority'),
        topics=('authorisation', 'perimeter'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
