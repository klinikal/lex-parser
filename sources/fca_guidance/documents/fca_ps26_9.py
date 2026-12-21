"""fca-ps26-9: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_9
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-9",
    reference="PS26/9",
    title="PS26/9: Crypto Regime: Admissions & Disclosures and Market Abuse Regime for Cryptoassets",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-9.pdf",
    # no publication page of its own; this FCA page hosts the PDF ("Read PS26/9 (PDF)")
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF prints "June 2026"; the hosting page says "Published: 30/06/2026" (read 2026-11-22)
    published="2026-06-30",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The regime applies from 25 October 2027 (the hosting page: 'The full scope of regulated activities "
                 "under the regime will expand from 25 October 2027'). Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="June 2026",
    numbered_paragraphs=234,
    layout=scheme_ps26_9.LAYOUT,
    scheme=scheme_ps26_9.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Glossary, a two-column table (pp 4-5)",
        "Annex 1 List of non-confidential respondents (pp 71-72)",
        "Annex 2 Abbreviations used in this paper (pp 73-74)",
        "Annex 3 Compatibility statement (pp 75-80)",
        "Appendix 1 Made rules (legal instrument) (pp 81-214)",
    ),
    tags=GuidanceTags(
        about='FCA final rules on cryptoasset admissions, disclosures and the market abuse regime.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=('cryptoasset-firm',),
        topics=("market-abuse", "admissions-disclosures"),
        source_note='Title and chapter headings (admissions and disclosures, market abuse for cryptoassets).',
    ),
)
