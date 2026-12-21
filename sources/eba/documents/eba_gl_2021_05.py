"""eba-gl-2021-05: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2021_05
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2021-05",
    reference="EBA/GL/2021/05",
    title="Guidelines on internal governance under Directive 2013/36/EU",
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/document_library/Publications/"
        "Guidelines/2021/1016721/Final%20report%20on%20Guidelines%20on%20internal%20governance%20under%20CRD.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/"
        "internal-governance/guidelines-internal-governance-under-crd"
    ),
    published="2021-07-02",
    applies_from="2021-12-31",
    # The PDF prints the notification deadline as the placeholder "([dd.mm.yyyy])".
    compliance_deadline=None,
    # Status: the EBA has published revised internal governance guidelines (CRD VI), not yet applicable, so
    # this stays in force until they are. superseded_by stays empty until then.
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 2 July 2021",
    numbered_paragraphs=244,  # 1-234 plus the 10 items of Annex I
    layout=scheme_gl_2021_05.LAYOUT,
    scheme=scheme_gl_2021_05.SCHEME,
    supersedes=("EBA/GL/2017/11",),
    tags=GuidanceTags(
        about="EBA's current internal-governance guidelines for banks and investment firms under CRD IV: management body, committees, risk culture, internal controls, outsourcing policy and business continuity (replaces EBA/GL/2017/11).",
        instruments=("eu-crd", "eu-crr"),
        firm_types=("bank", "investment-firm", "competent-authority"),
        topics=("governance", "outsourcing", "operational-resilience"),
        source_note="Title page, full contents (Titles I-VII, Annex I), Subject matter/Addressees/Scope (ch.2); outsourcing policy (section 8) and Title VI business continuity.",
    ),
)
