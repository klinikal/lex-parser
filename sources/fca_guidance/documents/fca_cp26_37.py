"""fca-cp26-37: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_cp26_37
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-cp26-37",
    reference="CP26/37",
    title="CP26/37: Senior Managers & Certification Regime Review: Phase 2",
    doc_type="consultation_paper",
    pdf_url="https://www.fca.org.uk/publication/consultation/cp26-37.pdf",
    landing_url="https://www.fca.org.uk/publications/consultation-papers/cp26-37-senior-managers-certification-regime-review-phase-2",
    # the PDF prints "October 2026"; the landing page says "First published: 22/10/2026" (read 2026-11-22)
    published="2026-10-22",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/consultation-papers/cp26-37-senior-managers-certification-regime-review-phase-2",
    status="consultation_open",
    responses_close="2027-01-22",  # "by 22 January 2027" (CP26/37 1.17; the page: "Consultation closes 22/01/2027"),
    status_as_of="2026-11-22",
    version="October 2026",
    numbered_paragraphs=224,
    layout=scheme_cp26_37.LAYOUT,
    scheme=scheme_cp26_37.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 Questions in this paper (pp 41-42): the same questions, printed in chapters 3-5",
        "Annex 2 Cost benefit analysis (pp 43-59)",
        "Annex 3 Analytical tables (pp 60-66)",
        "Annex 4 Compatibility statement (pp 67-71)",
        "Annex 5 Abbreviations used in this paper (pp 72-73)",
        "Appendix 1 Draft Handbook text (pp 74-429)",
    ),
    tags=GuidanceTags(
        about='FCA consultation (phase 2) on changes to the Senior Managers and Certification Regime, for all SM&CR firms.',
        instruments=("uk-fsma-2000", "fca-sysc"),
        firm_types=("all-regulated-firms", "bank", "insurer"),
        topics=("smcr", "governance"),
        source_note='Title page and ch 1-2 (phase 2 of the SM&CR review) plus the contents list; the md notes on scope.',
    ),
)

# Options for the advisory landing check (tests/test_landing.py): what the printing needs declared.
# "a. b. c." are the three limbs of 5.14, set in running prose
LANDING = dict(declared_lists=("p5.14:a.",))
