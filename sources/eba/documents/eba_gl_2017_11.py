"""eba-gl-2017-11: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2017_11
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2017-11",
    reference="EBA/GL/2017/11",
    title="Guidelines on internal governance under Directive 2013/36/EU",
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/documents/10180/1972987/"
        "eb859955-614a-4afb-bdcd-aaa664994889/"
        "Final%20Guidelines%20on%20Internal%20Governance%20(EBA-GL-2017-11).pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/"
        "internal-governance/guidelines-internal-governance-under-crd"
    ),
    published="2017-09-26",
    applies_from="2018-06-30",
    # The PDF prints the notification deadline as the placeholder "([dd.mm.yyyy])".
    compliance_deadline=None,
    # Repealed by EBA/GL/2021/05 from 31 December 2021. superseded_by is set here by a person; nothing infers
    # it.
    status="repealed",
    status_as_of="2026-11-21",
    version="Final Report, 26 September 2017",
    numbered_paragraphs=226,  # 1-217 plus the 9 items of Annex I
    layout=scheme_gl_2017_11.LAYOUT,
    scheme=scheme_gl_2017_11.SCHEME,
    superseded_by=("EBA/GL/2021/05",),
    tags=GuidanceTags(
        about="EBA's 2017 internal-governance guidelines for banks and investment firms under CRD IV: management body, committees, risk culture, internal controls, outsourcing policy and business continuity (replaced by EBA/GL/2021/05).",
        instruments=("eu-crd", "eu-crr"),
        firm_types=("bank", "investment-firm", "competent-authority"),
        topics=("governance", "outsourcing", "operational-resilience"),
        source_note="Title page, full contents (Titles I-VII, Annex I), Subject matter/Addressees/Scope (ch.2); outsourcing policy (section 8) and Title VI business continuity.",
    ),
)
