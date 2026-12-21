"""esma75-453128700-1039: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1039
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-453128700-1039",
    reference="ESMA75-453128700-1039",
    title=(
        "Guidelines on supervisory practices for competent authorities to prevent and detect market abuse "
        "under the Markets in Crypto Assets Regulation (MiCA)"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-07/"
        "ESMA75-453128700-1039_Guidelines_on_supervisory_practices_to_prevent_and_detect_market_abuse__MiCA_.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-supervisory-practices-prevent-and-detect-market-abuse-under-mica",
    published="2025-07-09",  # cover date
    # The scope says "from three months from the date of their publication ... in all EU languages" and
    # the reporting section "within two months of the date of publication ... in all official languages".
    # ESMA's news item says the guidelines "will be translated into all EU languages ... and will start
    # applying three months after that date". The translations' files on esma.europa.eu carry a
    # Last-Modified of 9 Sep 2025 (ES 13:56, FR 13:57 UTC; read 2026-11-21), so publication in all
    # languages is taken as 2025-09-09: ASSUMPTION, labelled inferred.
    applies_from="2025-12-09",
    compliance_deadline="2025-11-09",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 9 July 2025",
    supersedes=(),
    dates_basis=(
        "inferred: the scope (three months) and the reporting section (two months) run from publication in "
        "all EU official languages. ESMA's news item says the guidelines apply three months after the "
        "translations are published, but no page states that date; the ES and FR translation files on "
        "esma.europa.eu were last modified on 9 September 2025 (HTTP Last-Modified, read 2026-11-21), so that is "
        "taken as the date of publication in all languages: application 9 December 2025, notification "
        "deadline 9 November 2025. The earlier value (9 September 2025 for both) assumed the three months "
        "ran from the cover date and was wrong on that reading. Re-check against the competent authorities' "
        "compliance table ESMA75-113276571-1625 if a date appears there"
    ),
    numbered_paragraphs=39,
    layout=scheme_1039.LAYOUT,
    scheme=scheme_1039.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines for regulators on supervisory practices to prevent and detect market abuse in crypto-assets under MiCA.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=("market-abuse",),
        source_note='Full contents list re-read. Title, Scope (Who/What: Art 92(3) MiCA), contents list.',
    ),
)
