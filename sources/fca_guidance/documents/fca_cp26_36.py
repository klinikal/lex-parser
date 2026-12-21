"""fca-cp26-36: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_cp26_36
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-cp26-36",
    reference="CP26/36",
    title="CP26/36: Cryptoasset perimeter guidance",
    doc_type="consultation_paper",
    pdf_url="https://www.fca.org.uk/publication/consultation/cp26-36.pdf",
    landing_url="https://www.fca.org.uk/publications/consultation-papers/cp26-36-cryptoasset-perimeter-guidance",
    # the PDF prints "October 2026"; the landing page says "First published: 21/10/2026", "Consultation opens
    # 21/10/2026", "Consultation closes 18/11/2026" (read 2026-11-21)
    published="2026-10-21",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/consultation-papers/cp26-36-cryptoasset-perimeter-guidance",
    # closed three days before status_as_of; the final guidance will be in a later policy statement
    status="consultation_closed",
    responses_close="2026-11-18",
    status_as_of="2026-11-21",
    version="October 2026",
    numbered_paragraphs=43,
    layout=scheme_cp26_36.LAYOUT,
    scheme=scheme_cp26_36.SCHEME,
    not_modelled=(
        "contents (p2)",
        "Annex 1 Questions in this paper (pp 15-16): the same questions, printed in chapters 2-6",
        "Annexes 2-4: cost benefit analysis, compatibility statement, abbreviations (pp 17-23)",
        "Appendix 1 Draft Handbook text (pp 24-61)",
    ),
    tags=GuidanceTags(
        about='FCA consultation on perimeter guidance (PERG) for the UK cryptoasset regime: what activities need authorisation, and the proposed exclusions.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=("cryptoasset-firm",),
        topics=("perimeter", "stablecoin", "crypto-asset-services", "safeguarding"),
        source_note='Title page, contents (decentralisation, safeguarding exclusions, qualifying stablecoins, proprietary trading, technical service providers) and ch 1 Background.',
    ),
)
