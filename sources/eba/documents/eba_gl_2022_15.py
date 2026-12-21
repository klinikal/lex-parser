"""eba-gl-2022-15: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme as scheme_gl_2022_15
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2022-15",
    reference="EBA/GL/2022/15",
    title=(
        "Guidelines on the use of Remote Customer Onboarding Solutions "
        "under Article 13(1) of Directive (EU) 2015/849"
    ),
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/document_library/Publications/"
        "Guidelines/2022/EBA-GL-2022-15%20GL%20on%20remote%20customer%20onboarding/"
        "1043884/Guidelines%20on%20the%20use%20of%20Remote%20Customer%20Onboarding%20Solutions.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/legacy/regulation-and-policy/regulatory-activities/"
        "anti-money-laundering-and-countering-financing-4"
    ),
    published="2022-11-22",
    applies_from="2023-10-02",
    compliance_deadline="2023-05-30",
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 22 November 2022",
    numbered_paragraphs=54,
    layout=scheme_gl_2022_15.LAYOUT,
    scheme=scheme_gl_2022_15.SCHEME,
    tags=GuidanceTags(
        about="EBA's guidelines on remote customer onboarding: what credit and financial institutions must do for digital identity checks under AML rules, including reliance on third parties and ICT risk.",
        instruments=("eu-amld",),
        firm_types=("bank", "payment-institution", "e-money-institution", "competent-authority"),
        topics=("aml", "customer-due-diligence", "data-protection", "outsourcing", "ict-risk"),
        source_note="Title, contents (sections 4.1-4.7: policies, information acquisition, document authenticity, identity matching, third parties and outsourcing, ICT and security risk), Executive Summary and Addressees.",
    ),
)
