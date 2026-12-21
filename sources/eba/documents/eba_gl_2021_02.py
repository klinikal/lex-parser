"""eba-gl-2021-02: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2021_02
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2021-02",
    reference="EBA/GL/2021/02",
    title=(
        "Guidelines on customer due diligence and the factors credit and financial institutions should "
        "consider when assessing the money laundering and terrorist financing risk associated with "
        "individual business relationships and occasional transactions (‘The ML/TF Risk Factors "
        "Guidelines’) under Articles 17 and 18(4) of Directive (EU) 2015/849 (consolidated version, "
        "amended by EBA/GL/2023/03)"
    ),
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/document_library/Publications/Guidelines/2023/"
        "EBA-GL-2023-03/1061654/Guidelines%20ML%20TF%20Risk%20Factors_conslidated.pdf.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/legacy/regulation-and-policy/regulatory-activities/"
        "anti-money-laundering-and-countering-financing-1"
    ),
    published="2021-03-01",
    applies_from="2021-10-07",
    compliance_deadline="2021-09-07",
    status="in_force",
    status_as_of="2026-11-21",
    version="Official consolidated version, amended by EBA/GL/2023/03 (3 October 2023)",
    numbered_paragraphs=369,
    layout=scheme_gl_2021_02.LAYOUT,
    scheme=scheme_gl_2021_02.SCHEME,
    # The text served is the EBA's own 2023 consolidation. EBA/GL/2024/01 applies from 30 Dec 2024
    # and is NOT in it: every provision says so, and the amending text is its own document.
    # Hand-listed: only what the consolidation carries and that has no registry entry here. What
    # applies but is NOT in the text (EBA/GL/2024/01) is derived from the registry: see amendments_of.
    # EBA/GL/2023/03: the date is the one the consolidation's cover prints, "03.10.2023" beside "A1 EBA/GL/2023/03" under
    # "Application date" (checked against the PDF 2026-11-22). The note records what else is known: the EBA's own French
    # translation of the guideline (checked 2026-11-21) prints 03.10.2023 as the notification deadline and "03.11.2023"
    # as the date it applies from, so the cover's date may be the notification deadline. Pinned in test_gl_2021_02.py.
    amended_by=(("EBA/GL/2023/03", "incorporated", "2023-10-03",
                 "applies_from is the date the consolidated version's cover prints under Application date (03.10.2023). The "
                 "EBA's French translation of EBA/GL/2023/03 prints 03.10.2023 as the notification deadline and 03.11.2023 "
                 "as the application date (an inference, not printed in the English PDF: translations published 3 August "
                 "2023 plus 2 and plus 3 months), so the true application date may be 2023-11-03"),),
    tags=GuidanceTags(
        about="EBA's ML/TF risk factors guidelines: how credit and financial institutions (banks, e-money issuers, money remitters, investment firms, insurers and others) assess customer risk and apply due diligence (consolidated version).",
        instruments=("eu-amld",),
        firm_types=("bank", "e-money-institution", "payment-institution", "money-service-business", "investment-firm", "insurer", "competent-authority"),
        topics=("aml", "customer-due-diligence"),
        source_note="Title page, scope/addressees (paras 5-10), and Guidelines 1-20 headings (general Title I; sectoral Title II: correspondent banking, retail banks, e-money, remitters, wealth, trade finance, life insurance, investment firms and funds, crowdfunding, PISPs, corporate finance).",
    ),
)
