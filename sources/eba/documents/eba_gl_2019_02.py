"""eba-gl-2019-02: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2019_02
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2019-02",
    reference="EBA/GL/2019/02",
    title="Guidelines on outsourcing arrangements",
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/documents/10180/2551996/"
        "38c80601-f5d7-4855-8ba3-702423665479/"
        "EBA%20revised%20Guidelines%20on%20outsourcing%20arrangements.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/"
        "internal-governance/guidelines-third-party-risk-management"
    ),
    published="2019-02-25",
    applies_from="2019-09-30",
    # The PDF prints "25/04/20219" (sic); the EBA's own deadline is 25 April 2019.
    compliance_deadline="2019-04-25",
    # Status: the EBA has published guidelines on the sound management of third-party risk related to non-ICT
    # services (final report, not yet applicable) that will repeal these once applicable. superseded_by stays
    # empty until then.
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 25 February 2019",
    numbered_paragraphs=119,
    layout=scheme_gl_2019_02.LAYOUT,
    scheme=scheme_gl_2019_02.SCHEME,
    tags=GuidanceTags(
        about="EBA's outsourcing guidelines: how banks, investment firms, payment and e-money institutions govern and control outsourced functions, plus supervisory conditions and expectations for competent authorities.",
        instruments=("eu-crd", "eu-psd2", "eu-emd2"),
        firm_types=("bank", "investment-firm", "payment-institution", "e-money-institution", "competent-authority"),
        topics=("outsourcing", "governance", "ict-risk", "operational-resilience", "authorisation"),
        source_note="Title page, full contents (Titles I-V incl. due diligence, sub-outsourcing, data and systems security, exit strategies), Addressees/Scope (ch.2) and background paras 15-46.",
    ),
)
