"""esma75-223375936-6132: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_6132
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-223375936-6132",
    reference="ESMA75-223375936-6132",
    title=(
        "Guidelines on the specification of Union standards for the maintenance of systems and security access "
        "protocols for offerors and persons seeking admission to trading of crypto-assets other than "
        "asset-referenced tokens and e-money tokens"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-02/"
        "ESMA75-223375936-6132_Guidelines_on_maintenance_of_systems_and_security_access_protocols_under_MiCA.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-maintenance-systems-and-security-access-protocols-under-mica",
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
        "publication in all EU official languages; the PDF is dated 26 February 2025 and the date of the "
        "translations has not been checked, so both dates assume the same day"
    ),
    numbered_paragraphs=30,
    layout=scheme_6132.LAYOUT,
    scheme=scheme_6132.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on IT systems and security access protocols for crypto-asset offerors and persons seeking admission to trading under MiCA.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('ict-risk',),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
