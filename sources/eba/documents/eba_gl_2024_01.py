"""eba-gl-2024-01: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2024_01
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2024-01",
    reference="EBA/GL/2024/01",
    title=(
        "Guidelines amending Guidelines EBA/GL/2021/02 on customer due diligence and the factors credit "
        "and financial institutions should consider when assessing the money laundering and terrorist "
        "financing risk associated with individual business relationships and occasional transactions "
        "(‘The ML/TF Risk Factors Guidelines’) under Articles 17 and 18(4) of Directive (EU) 2015/849"
    ),
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/2024-01/a3e89f4f-fbf3-4bd6-9e07-35f3243555b3/"
        "Final%20Amending%20%20Guidelines%20on%20MLTF%20Risk%20Factors.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/legacy/regulation-and-policy/regulatory-activities/"
        "anti-money-laundering-and-countering-financing-1"
    ),
    published="2024-01-16",
    applies_from="2024-12-30",
    compliance_deadline="2024-08-28",
    # This is an amending guideline. Its paragraphs are instructions that quote replacement text; nothing
    # applies them and no consolidation is built from them (see amends below).
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 16 January 2024",
    numbered_paragraphs=35,
    layout=scheme_gl_2024_01.LAYOUT,
    scheme=scheme_gl_2024_01.SCHEME,
    amends=("EBA/GL/2021/02",),
    tags=GuidanceTags(
        about='EBA amendments to the ML/TF risk factors guidelines adding crypto-asset and CASP money laundering risk factors.',
        instruments=('eu-amld', 'eu-mica'),
        firm_types=('cryptoasset-firm', 'bank', 'payment-institution', 'e-money-institution'),
        topics=('aml', 'authorisation'),
        source_note='Title, contents and Executive Summary (amends EBA/GL/2021/02 to add crypto-asset/CASP risk factors).',
    ),
)
