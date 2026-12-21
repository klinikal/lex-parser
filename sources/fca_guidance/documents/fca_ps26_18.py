"""fca-ps26-18: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_18
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-18",
    reference="PS26/18",
    title="PS26/18: Cryptoasset Perimeter Guidance",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-18.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps26-18-cryptoasset-perimeter-guidance",
    # the PDF prints "September 2026"; the page says "Published: 16/09/2026" (read 2026-11-22)
    published="2026-09-16",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps26-18-cryptoasset-perimeter-guidance",
    applies_from="2027-10-25",
    applies_note="The new regulated cryptoasset activities start on 25 October 2027 (PS26/18 1.1 and 1.18; the page: "
                 "'From 25 October 2027, the ... Cryptoassets Regulations 2026 will introduce new regulated "
                 "activities'). Not yet applicable.",
    status="published",
    status_as_of="2026-11-22",
    version="September 2026",
    numbered_paragraphs=128,
    layout=scheme_ps26_18.LAYOUT,
    scheme=scheme_ps26_18.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of non-confidential respondents (pp 32-33)",
        "Annex 2 Cost benefit analysis (p34)",
        "Annex 3 Compatibility statement (p35)",
        "Annex 4 Abbreviations used in this paper (pp 36-37)",
        "Appendix 1 Made rules (legal instrument) (pp 38-140)",
    ),
    tags=GuidanceTags(
        about='FCA final perimeter guidance (PERG) on which cryptoasset activities need authorisation.',
        instruments=("uk-cryptoassets-regs-2026", "uk-mlrs-2017"),
        firm_types=("cryptoasset-firm",),
        topics=("perimeter", "stablecoin", "crypto-asset-services", "aml"),
        source_note="Ch 1 (PERG purpose) and 'Who this affects'.",
    ),
)
