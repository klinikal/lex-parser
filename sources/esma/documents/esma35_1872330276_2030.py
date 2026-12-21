"""esma35-1872330276-2030: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_2030
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-1872330276-2030",
    reference="ESMA35-1872330276-2030",
    title=(
        "Guidelines on situations in which a third-country firm is deemed to solicit clients established "
        "or situated in the EU and the supervision practices to detect and prevent circumvention of the "
        "reverse solicitation exemption under the Markets in Crypto Assets Regulation (MiCA)"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-02/"
        "ESMA35-1872330276-2030_Guidelines_on_reverse_solicitation_under_MiCA.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-reverse-solicitation-under-mica",
    published="2025-02-26",  # cover date
    # ASSUMPTION: para 3, 60 calendar days from publication in all EU languages; the date of the
    # translations is not on the PDF. Verify before ship.
    applies_from="2025-04-27",
    # ASSUMPTION: paras 8-9, two months from publication in all languages. Verify before ship.
    compliance_deadline="2025-04-26",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 26 February 2025",
    supersedes=(),
    dates_basis=(
        "inferred: para 3 (60 calendar days) and paras 8-9 (two months) run from publication in all EU "
        "official languages. ESMA's MiCA Level 2 and 3 table (ESMA75-113276571-1510) says the guidelines "
        "were published on 26 February 2025 and that translations have been published, without a date for "
        "them; both dates here assume the same day"
    ),
    numbered_paragraphs=40,
    layout=scheme_2030.LAYOUT,
    scheme=scheme_2030.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on when a third-country firm is soliciting EU clients under MiCA (reverse solicitation); for crypto-asset firms and national regulators.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('crypto-asset-services', 'perimeter'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
