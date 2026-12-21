"""eba-gl-2019-04: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2019_04
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2019-04",
    reference="EBA/GL/2019/04",
    title="Guidelines on ICT and security risk management (consolidated version, amended by EBA/GL/2025/02)",
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/2026-05/c8fb6168-0aef-42f6-8da9-114a8baf21b9/"
        "Consolidated%20version%20of%20EBA%20ameding%20Guidelines%20on%20ICT%20and%20security%20risk%20management.pdf"
    ),
    landing_url="https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/internal-governance",
    published="2026-05-19",
    published_basis="the date of this consolidated version, as its cover prints it (19 May 2026, and 19.05.2026 beside \"EBA/GL/2019/04 (consolidated version)\"); the PDF prints no date of first publication of the guideline",
    applies_from="2020-06-30",
    compliance_deadline="2025-05-20",
    status="in_force",
    status_as_of="2026-11-21",
    version="Consolidated version, 19 May 2026 (amended by EBA/GL/2025/02)",
    numbered_paragraphs=16,  # 1-9 and 92-98
    layout=scheme_gl_2019_04.LAYOUT,
    scheme=scheme_gl_2019_04.SCHEME,
    # the consolidation carries the amendment; the amended text is the EBA's, not ours
    amended_by=(("EBA/GL/2025/02", "incorporated", "2025-05-20"),),
    tags=GuidanceTags(
        about="EBA's ICT and security risk management guidelines for payment service providers (consolidated, as amended 2025; read with DORA).",
        instruments=("eu-psd2", "eu-emd2", "eu-dora"),
        firm_types=("payment-institution", "e-money-institution", "competent-authority", "bank"),
        topics=("ict-risk", "operational-resilience"),
        source_note="Full text (short consolidated version): cover, Subject matter/Scope/Addressees (paras 5-8, PSPs under PSD2 incl. exempt persons and EMD2 exempt entities; complements DORA).",
    ),
)
