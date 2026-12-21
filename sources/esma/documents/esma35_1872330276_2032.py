"""esma35-1872330276-2032: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_2032
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-1872330276-2032",
    reference="ESMA35-1872330276-2032",
    title=(
        "Guidelines on the procedures and policies, including the rights of clients, in the context of "
        "transfer services for crypto-assets under the Markets in Crypto Assets Regulation (MiCA) on "
        "investor protection"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-02/"
        "ESMA35-1872330276-2032_Guidelines_on_transfer_services_for_crypto-assets_under_MiCA.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-transfer-services-crypto-assets-under-mica",
    published="2025-02-26",  # cover date
    # ASSUMPTION: scope paragraph, 60 calendar days from publication in all EU languages (undated).
    applies_from="2025-04-27",
    # ASSUMPTION: reporting paragraphs, two months from publication in all languages.
    compliance_deadline="2025-04-26",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 26 February 2025",
    supersedes=(),
    dates_basis=(
        "inferred: the scope paragraph (60 calendar days) and the reporting paragraphs (two months) run from "
        "publication in all EU official languages; the PDF is dated 26 February 2025 and ESMA's MiCA Level 2 "
        "and 3 table gives no date for the translations, so both dates assume the same day"
    ),
    numbered_paragraphs=25,
    layout=scheme_2032.LAYOUT,
    scheme=scheme_2032.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on policies and client rights for crypto-asset transfer services under MiCA; for CASPs and regulators.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('crypto-asset-services', 'conduct-of-business'),
        source_note='Full contents list re-read. Title page, Scope (Who/What), contents list.',
    ),
)
