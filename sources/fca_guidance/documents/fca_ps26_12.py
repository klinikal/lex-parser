"""fca-ps26-12: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_12
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-12",
    reference="PS26/12",
    title="PS26/12: Crypto Regime: A Prudential Regime for Cryptoasset Firms",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-12.pdf",
    # no publication page of its own; this FCA page hosts the PDF ("Read PS26/12 (PDF)")
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF prints "June 2026"; the hosting page says "Published: 30/06/2026" (read 2026-11-21)
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The regime applies from 25 October 2027 (the hosting page: 'The full scope of regulated activities "
                 "under the regime will expand from 25 October 2027'; the PDF: 'the start of the regime on 25 "
                 "October 2027'). Not yet applicable.",
    status="published",
    status_as_of="2026-11-21",
    version="June 2026",
    numbered_paragraphs=234,
    layout=scheme_ps26_12.LAYOUT,
    scheme=scheme_ps26_12.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of non-confidential respondents (p75)",
        "Annex 2 Abbreviations used in this paper (pp 76-78)",
        "Appendix 1 Made rules (legal instruments) (pp 79-244)",
    ),
    tags=GuidanceTags(
        about='FCA final prudential rules (capital and liquidity) for cryptoasset firms.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=('cryptoasset-firm',),
        topics=('prudential',),
        source_note='Ch 1 and 2 (CRYPTOPRU, COREPRU, qualifying stablecoin issuers).',
    ),
)
