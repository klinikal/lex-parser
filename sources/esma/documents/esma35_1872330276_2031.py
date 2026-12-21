"""esma35-1872330276-2031: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_2031
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-1872330276-2031",
    reference="ESMA35-1872330276-2031",
    title=(
        "Guidelines on certain aspects of the suitability requirements and format of the periodic "
        "statement for portfolio management activities under the Markets in Crypto Assets Regulation (MiCA)"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-03/"
        "ESMA35-1872330276-2031_Guidelines_on_suitability_and_periodic_statement_MiCA.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-certain-aspects-suitability-requirements-and-format-periodic-statement",
    published="2025-03-26",  # cover date
    # ASSUMPTION: para 3, 60 calendar days from publication in all EU languages (translations undated).
    applies_from="2025-05-25",
    # ASSUMPTION: paras on reporting, two months from publication in all languages.
    compliance_deadline="2025-05-26",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 26 March 2025",
    supersedes=(),
    dates_basis=(
        "inferred: the scope paragraph (60 calendar days) and the reporting paragraphs (two months) run from "
        "publication in all EU official languages; the PDF is dated 26 March 2025 and the date of the "
        "translations has not been confirmed on ESMA's page (checked 2026-11-21: the landing page does not state "
        "it), so both dates assume the same day"
    ),
    numbered_paragraphs=109,
    layout=scheme_2031.LAYOUT,
    scheme=scheme_2031.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on suitability and periodic statements for crypto-asset advice and portfolio management under MiCA; for CASPs and regulators.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('suitability', 'crypto-asset-services', 'conduct-of-business'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
