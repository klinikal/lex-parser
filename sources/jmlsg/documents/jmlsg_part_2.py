"""jmlsg-part-2: one document of the registry (see documents/__init__.py)."""

from common.guidance_tags import GuidanceTags
from sources.jmlsg import scheme_part_2
from sources.jmlsg.documents._model import GuidanceDocument, LANDING

DOCUMENT = GuidanceDocument(
    slug="jmlsg-part-2",
    reference="JMLSG Part II",
    part="II",
    title="Prevention of money laundering/combating terrorist financing: Guidance for the UK financial sector, Part II: Sectoral guidance",
    pdf_url="https://www.jmlsg.org.uk/wp-content/uploads/2026/04/JMLSG-Guidance-Part-II_June-2023_updated-Dec-2025.pdf",
    landing_url=LANDING,
    version="June 2023, updated Dec 2025",
    layout=scheme_part_2.LAYOUT,
    scheme=scheme_part_2.SCHEME,
    numbered_paragraphs=1112,  # 1,112 numbered paragraphs over sectors 1-22; see README for what is and is not counted
    published="2023-06-01",
    updated="2025-12-01",  # the cover: "June 2023 (Updated December 2025)"
    not_modelled=("cover and contents (pp 1-2)",),
    tags=GuidanceTags(
        about="Sector-by-sector JMLSG anti-money laundering guidance, read with Part I, for banks, e-money, credit, investment, insurance and cryptoasset firms, including CDD and the cryptoasset travel rule.",
        instruments=("uk-mlrs-2017",),
        firm_types=("bank", "e-money-institution", "investment-firm", "money-service-business", "cryptoasset-firm", "insurer", "credit-union", "consumer-credit-firm"),
        topics=("aml", "customer-due-diligence", "crypto-asset-services", "travel-rule", "reporting"),
        source_note="Cover and contents list of 22 sectors, sector 1 opening paragraphs, and sector 22 headings (CDD, suspicious transactions, inter-cryptoasset transfer information, unhosted wallets).",
    ),
)
