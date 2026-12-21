"""fca-ps26-10: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_10
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-10",
    reference="PS26/10",
    title="PS26/10: Crypto Regime: Stablecoin issuance",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-10.pdf",
    # no publication page of its own; this FCA page hosts the PDF ("Read PS26/10 (PDF)")
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF prints "June 2026"; the hosting page says "Published: 30/06/2026" (read 2026-11-21)
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The regime applies from 25 October 2027 (the hosting page: 'The full scope of regulated activities "
                 "under the regime will expand from 25 October 2027'); this PDF does not state a date itself. "
                 "Not yet applicable.",
    status="published",
    status_as_of="2026-11-21",
    version="June 2026",
    numbered_paragraphs=146,
    layout=scheme_ps26_10.LAYOUT,
    scheme=scheme_ps26_10.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of non-confidential responses (p58)",
        "Annex 2 Abbreviations used in this paper (pp 59-60)",
        "Appendix 1 Made rules (legal instrument) (pp 61-158)",
    ),
    tags=GuidanceTags(
        about='FCA final rules for issuing UK stablecoins under the crypto regime.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=("cryptoasset-firm",),
        topics=("stablecoin", "authorisation", "safeguarding"),
        source_note='Title and ch 1 (stablecoin issuance in the crypto regime, FCA and Bank of England roles).',
    ),
)

# What describes this PDF's printing to the landing check (never what hides a finding); read by the tests and
# by scripts/ingest_guidance.py alike.
LANDING = dict(declared_lists=("p10.12:i.",))
