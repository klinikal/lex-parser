"""fca-cp26-38: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_cp26_38
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-cp26-38",
    reference="CP26/38",
    title="CP26/38: Financial Crime Guide updates",
    doc_type="consultation_paper",
    pdf_url="https://www.fca.org.uk/publication/consultation/cp26-38.pdf",
    landing_url="https://www.fca.org.uk/publications/consultation-papers/cp26-38-financial-crime-guide-updates",
    # the PDF prints "October 2026"; the landing page says "First published: 23/10/2026",
    # "Consultation opens 23/10/2026", "Consultation closes 24/12/2026" (read 2026-11-21)
    published="2026-10-23",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/consultation-papers/cp26-38-financial-crime-guide-updates",
    status="consultation_open",
    responses_close="2026-12-24",  # "by 24 December 2026" (CP26/38 para 1.16)
    status_as_of="2026-11-21",
    version="October 2026",
    numbered_paragraphs=48,
    layout=scheme_cp26_38.LAYOUT,
    scheme=scheme_cp26_38.SCHEME,
    not_modelled=(
        "contents (p2)",
        "Annex 1 Questions in this paper (p15): the same five questions, printed in chapters 2 and 3",
        "Annexes 2-4: cost benefit analysis, compatibility statement, abbreviations (pp 16-22)",
        "Appendix 1 Draft Handbook text (pp 23-91)",
    ),
    tags=GuidanceTags(
        about='FCA consultation on updating the Financial Crime Guide (FCG), for firms assessing financial crime systems and controls.',
        instruments=('uk-mlrs-2017',),
        firm_types=('all-regulated-firms',),
        topics=("customer-due-diligence", "data-protection"),
        source_note='Title page, contents and ch 1 Summary (financial crime systems and controls).',
    ),
)
