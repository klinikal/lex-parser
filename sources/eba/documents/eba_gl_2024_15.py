"""eba-gl-2024-15: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2024_15
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2024-15",
    reference="EBA/GL/2024/15",
    title=(
        "Guidelines on internal policies, procedures and controls to ensure the implementation of Union and national restrictive measures under Regulation (EU) 2023/1113"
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
    numbered_paragraphs=65,
    layout=scheme_gl_2024_15.LAYOUT,
    scheme=scheme_gl_2024_15.SCHEME,
    # The report's contents page lists the report's chapters, not these Guidelines' sections, so the printed
    # headings are declared here (as the PDF prints them) and the sections check compares the parse to them.
    declared_sections=(
        '1. Compliance and reporting obligations',
        'Status of these guidelines',
        'Reporting requirements',
        '2. Subject matter, scope and definitions',
        'Subject matter and scope of application',
        'Addressees',
        'Definitions',
        '3. Implementation',
        'Date of application',
        '4. Guidelines on internal policies, procedures and controls to ensure the implementation of Union and national restrictive measures under Regulation (EU) 2023/1113',
        'General provisions',
        '4.1 Restrictive measures screening',
        '4.1.1 Choice of screening system',
        '4.1.2 List management',
        '4.1.3 Defining the set of data to be screened',
        '4.1.4 Screening the customer base',
        '4.1.5 Screening of transfers of funds and crypto-assets',
        '4.1.6 Calibration',
        '4.1.7 Reliance on third parties and outsourcing',
        '4.2 Due diligence and verification measures for alert analysis',
        '4.2.1 Policies and procedures for the management and analysis of alerts',
        '4.2.2 Due diligence measures for alert analysis',
        '4.2.3 Assessing whether an entity is owned or controlled by a designated person',
        '4.2.4 Controls and due diligence measures to comply with sectoral restrictive measures',
        '4.2.5 Due diligence measures to detect attempts to circumvent restrictive measures',
        '4.3 Freezing and reporting measures',
        '4.3.1 Suspending the execution of transfers of funds and freezing funds',
        '4.3.2 Freezing of transfers of crypto-assets',
        '4.3.3 Reporting measures',
        '4.3.4 Procedures for exemptions or when restrictive measures are lifted',
        '4.4 Ensuring the ongoing effectiveness of restrictive measures screening policies, procedures and systems',
    ),
    tags=GuidanceTags(
        about="EBA guidelines on sanctions (restrictive measures) controls for PSPs and crypto-asset service providers when transferring funds or crypto-assets, under the Travel Rule regulation.",
        instruments=("eu-tfr",),
        firm_types=("bank", "payment-institution", "e-money-institution", "cryptoasset-firm", "competent-authority"),
        topics=("sanctions", "travel-rule", "crypto-asset-services", "reporting"),
        source_note="Title and contents of the report (second set, EBA/GL/2024/15): addressees (para 6: PSPs, CASPs) and section 4 (screening, alert due diligence, freezing and reporting, effectiveness).",
    ),
)
