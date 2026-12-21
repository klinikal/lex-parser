"""fca-ps26-6: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps26_6
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps26-6",
    reference="PS26/6",
    title="PS26/6: Senior Managers & Certification Regime Review",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps26-6.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps26-6-senior-managers-certification-regime-review",
    # the PDF prints "April 2026"; the page says "published: 21/04/2026" (read 2026-11-22)
    published="2026-04-21",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps26-6-senior-managers-certification-regime-review",
    applies_from="2026-04-24",
    applies_note="Most Phase 1 changes take effect on 24 April 2026 (PS26/6 1.16); others on 10 July 2026 (Table 2) and "
                 "1 September 2026 (the Conduct Rules changes aligned with PS25/23). In effect from 24 April 2026.",
    status="published",
    status_as_of="2026-11-22",
    version="April 2026",
    numbered_paragraphs=54,
    layout=scheme_ps26_6.LAYOUT,
    scheme=scheme_ps26_6.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-3)",
        "Annex 1 List of respondents (pp 19-22)",
        "Annex 2 Abbreviations used in this paper (pp 23-24)",
        "Appendix 1 Made rules (legal instrument) (pp 25-104)",
    ),
    tags=GuidanceTags(
        about='FCA final changes to the Senior Managers and Certification Regime (phase 1), for all SM&CR firms.',
        instruments=("uk-fsma-2000",),
        firm_types=("all-regulated-firms",),
        topics=("smcr", "governance"),
        source_note="Ch 1, 'Who this applies to' (1.2: SM&CR firms).",
    ),
)
