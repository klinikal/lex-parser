"""fca-gc26-9: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_gc26_9
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-gc26-9",
    reference="GC26/9",
    title="GC26/9: Cyber risk and resilience management",
    doc_type="guidance_consultation",
    pdf_url="https://www.fca.org.uk/publication/guidance-consultation/gc26-9.pdf",
    landing_url="https://www.fca.org.uk/publications/guidance-consultations/gc26-9-cyber-risk-resilience-management",
    # the PDF prints "19 November 2026"; the landing page says "Consultation opens 19/11/2026",
    # "Consultation closes 26/02/2027" (read 2026-12-23)
    published="2026-11-19",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/guidance-consultations/gc26-9-cyber-risk-resilience-management",
    status="consultation_open",
    responses_close="2027-02-26",
    status_as_of="2026-12-23",
    version="19 November 2026",
    numbered_paragraphs=142,
    layout=scheme_gc26_9.LAYOUT,
    scheme=scheme_gc26_9.SCHEME,
    not_modelled=(
        "the joint FCA GC26/9 and PRA CP17/26 consultation paper (pp 1-25): executive summary, overview, proposals, "
        "cost benefit analysis, consultation questions and how to respond; its chapters are numbered 1.1 again, as "
        "the draft guidance's are",
        "Annex 2 (pp 55-63): tables of existing requirements and publications the draft guidance refers to",
    ),
    tags=GuidanceTags(
        about='Joint FCA, PRA and Bank of England draft guidance on how firms should manage cyber risk and resilience, put out for consultation; scope is firms under SYSC 15A operational resilience, including e-money, payment and crypto firms.',
        instruments=("fca-sysc",),
        firm_types=("all-regulated-firms", "bank", "insurer"),
        topics=("operational-resilience", "ict-risk", "governance", "outsourcing", "incident-reporting"),
        source_note='Consultation paper executive summary and scope (para 2.8), and the outline of the draft guidance (chapters 1-8).',
    ),
)
