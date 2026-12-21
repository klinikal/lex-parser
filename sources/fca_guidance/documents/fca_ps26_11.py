"""fca-ps26-11: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_11
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-11",
    reference="PS26/11",
    title="PS26/11: Crypto Regime: Regulated Cryptoasset Activities",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-11.pdf",
    # PS26/11 has no publication page of its own; this FCA page hosts the PDF ("Read PS26/11 (PDF)")
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF prints "June 2026"; the hosting page says "Published: 30/06/2026" (read 2026-11-21)
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The regime applies from 25 October 2027 (the hosting page: 'The full scope of regulated activities "
                 "under the regime will expand from 25 October 2027'). Not yet applicable.",
    status="published",
    status_as_of="2026-11-21",
    version="June 2026",
    numbered_paragraphs=296,
    layout=scheme_ps26_11.LAYOUT,
    scheme=scheme_ps26_11.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of non-confidential respondents (pp 98-99)",
        "Annex 2 Abbreviations used in this paper (pp 100-102)",
        "Appendix 1 Made rules (legal instruments) (pp 103-265)",
    ),
    tags=GuidanceTags(
        about='FCA final rules on regulated cryptoasset activities such as custody, trading platforms and staking.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=("cryptoasset-firm",),
        topics=("authorisation", "conduct-of-business", "crypto-asset-services", "safeguarding"),
        source_note='Title and ch 1 (regulated cryptoasset activities).',
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(declared_lists=("s-43.u16:1.",))
