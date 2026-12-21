"""eba-gl-2024-14: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2024_14
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2024-14",
    reference="EBA/GL/2024/14",
    title=(
        "Guidelines on internal policies, procedures and controls to ensure the implementation of Union and national restrictive measures"
    ),
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/2024-11/eaeae49d-81a5-4154-8af9-5014f6ee8881/"
        "Final%20Report%20Guidelines%20restrictive%20measures%20.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/legacy/regulation-and-policy/regulatory-activities/"
        "anti-money-laundering-and-countering-financing-4"
    ),
    published="2024-11-14",
    applies_from="2025-12-30",
    # The PDF prints the notification deadline as the placeholder "[dd.mm.yyyy]".
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 14 November 2024",
    numbered_paragraphs=41,
    layout=scheme_gl_2024_14.LAYOUT,
    scheme=scheme_gl_2024_14.SCHEME,
    # The report's contents page lists the report's chapters, not these Guidelines' sections, so the printed
    # headings are declared here (as the PDF prints them) and the sections check compares the parse to them.
    declared_sections=(
        '1. Compliance and reporting obligations',
        'Status of these guidelines',
        'Reporting requirements',
        '2. Subject matter, scope and definitions',
        'Subject matter and scope of application',
        'Addressees',
        'Definition',
        '3. Implementation',
        'Date of application',
        '4. Guidelines on internal policies, procedures and controls to ensure the implementation of Union and national restrictive measures',
        'General provisions',
        '4.1 Governance framework and the role of the management body',
        '4.1.1 The role of the management body in its supervisory function',
        '4.1.2 The role of the management body in its management function',
        '4.1.3 The role of the senior staff member in charge of compliance with restrictive measures',
        '4.1.3.1 Appointing the senior staff member',
        '4.1.3.2 The role of the senior staff member',
        '4.2 Conducting a restrictive measures exposure assessment',
        '4.3 Ensuring the ongoing effectiveness of restrictive measures policies, procedures and controls',
        '4.4 Training',
    ),
    tags=GuidanceTags(
        about="EBA guidelines on internal policies and controls for implementing EU and national sanctions (restrictive measures) at banks, payment and e-money firms.",
        instruments=("eu-crd", "eu-psd2", "eu-emd2"),
        firm_types=("bank", "payment-institution", "e-money-institution", "competent-authority"),
        topics=("sanctions", "governance"),
        source_note="Title, contents, Addressees (para 6) and section 4 headings (governance, exposure assessment, ongoing effectiveness, training) of the first of two guidelines in the report.",
    ),
)
