"""eba-gl-2024-11: one document of the registry (see documents/__init__.py)."""

from sources.eba import scheme_gl_2024_11
from common.guidance_tags import GuidanceTags
from sources.eba.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="eba-gl-2024-11",
    reference="EBA/GL/2024/11",
    title=(
        "Guidelines on information requirements in relation to transfers of funds and certain "
        "crypto-assets transfers under Regulation (EU) 2023/1113 (‘Travel Rule Guidelines’)"
    ),
    pdf_url=(
        "https://www.eba.europa.eu/sites/default/files/2024-07/6de6e9b9-0ed9-49cd-985d-c0834b5b4356/"
        "Travel%20Rule%20Guidelines.pdf"
    ),
    landing_url=(
        "https://www.eba.europa.eu/legacy/regulation-and-policy/regulatory-activities/"
        "anti-money-laundering-and-countering-financing-4"
    ),
    published="2024-07-04",
    applies_from="2024-12-30",
    # The PDF prints the notification deadline as the placeholder "[dd.mm.yyyy]".
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-21",
    version="Final Report, 4 July 2024",
    numbered_paragraphs=94,
    layout=scheme_gl_2024_11.LAYOUT,
    scheme=scheme_gl_2024_11.SCHEME,
    supersedes=("JC/GL/2017/16",),
    # The PDF has a contents page only for the report's four chapters, not for these Guidelines, so the headings
    # are declared here as printed. Two misprints are kept as printed: the ninth section of chapter 4 is numbered
    # "4.5." again, and "4.6." is followed on the same line by the heading of its first sub-section, whose number
    # ("4.6.1.") the PDF does not print.
    declared_sections=(
        '1. Compliance and reporting obligations',
        'Status of these Guidelines',
        'Reporting requirements',
        '2. Subject matter, scope and definitions',
        'Subject matter and scope of application',
        'Addressees',
        'Definitions',
        '3. Implementation',
        'Date of application',
        'Repeal',
        '4. Information requirements in relation to transfers of funds and certain crypto-asset transfers under Regulation (EU) 2023/1113',
        '4.1. General provisions',
        '4.2. Exclusion from the scope of Regulation (EU) 2023/1113 and derogations',
        '4.2.1. Determining whether a card, instrument or device is used exclusively to pay for goods or services as referred to in Article 2(3), point (a), and (5), point (b), of Regulation (EU) 2023/1113',
        '4.2.2. Linked transfers in relation to the EUR 1 000 threshold as referred to in Articles 2(5), point (c), 5(2), 6(2) and 7(3) of Regulation (EU) 2023/1113',
        '4.3. Transmitting and receiving information with the transfer in accordance with Articles 4 to 8, 10 to 12, 14 to 17 and 19 to 21 of Regulation (EU) 2023/1113',
        '4.3.1. Messaging or payment and settlement systems',
        '4.3.2. Multi-intermediation and cross-border transfers',
        '4.4. Information to be transmitted with the transfer in accordance with Articles 4 and 14 of Regulation (EU) 2023/1113',
        '4.4.1. Providing the payment account number of the payer in accordance with Article 4(1), point (b), of Regulation (EU) 2023/1113, and of the payee (Article 4(2), point (b), of Regulation (EU) 2023/1113)',
        '4.4.2. Providing the name of the payer, the payee, the originator and the beneficiary respectively in accordance with Articles 4(1), point (a), 4(2), point (a), 14(1), point (a), and 14(2), point (a), of Regulation (EU) 2023/1113',
        '4.4.3. Providing the address of the payer and of the originator including the name of the country, official personal document number, and customer identification number or, alternatively, the date and place of birth of the payer in accordance with Articles 4(1), point (c), and 14(1), point (d), of Regulation (EU) 2023/1113',
        '4.4.4. Providing an equivalent identifier to the LEI of the payer, the payee, the originator and the beneficiary in accordance with Articles 4(1), point (d), 4(2), point (c), 14(1), point (e), and 14(2), point (d), of Regulation (EU) 2023/1113',
        '4.5. Detecting missing information in accordance with Articles 7, 11, 16 and 20 of Regulation (EU) 2023/1113',
        '4.5.1. Procedures to detect missing information in accordance with Articles 7, 11, 16 and 20 of Regulation (EU) 2023/1113',
        '4.5.2. Admissible characters or inputs checks on transfers of funds in accordance with Articles 7(1) and 11(1) of Regulation (EU) 2023/1113',
        '4.5.3. Monitoring of transfers in accordance with Articles 7(2), 11(2), 16(1) and 20 of Regulation (EU) 2023/1113',
        '4.5.4. Missing information checks in accordance with Articles 7 (2), 11 (2), 16 (1) and 20 of Regulation (EU) 2023/1113',
        '4.6. Transfers with missing or incomplete information in accordance with Articles 8, 12, 17 and 21 of Regulation (EU) 2023/1113',
        'Risk-based procedures for determining whether to execute, reject or suspend a transfer in accordance with Articles 8(1), 12, 17(1) and 21(1) of Regulation (EU) 2023/1113',
        '4.6.2. Rejecting or returning a transfer in accordance with Articles 8(1), point (a), 12, point (a), 17(1), point (a), and 21(1), point (a), of Regulation (EU) 2023/1113',
        '4.6.3. Requesting required information in accordance with Articles 8(1), point (b), 12(1), point (b), 17(1), point (b), and 21 (1), point (b), of Regulation (EU) 2023/1113',
        '4.6.4. Executing a transfer in accordance with Articles 8(1), 12(1), 17(1) and 21(1) of Regulation (EU) 2023/1113',
        '4.6.5. Detecting missing or incomplete information after executing a transfer in accordance with Articles 8(1), 12(1), 17(1) and 21(1) of Regulation (EU) 2023/1113',
        '4.7. Repeatedly failing PSPs, CASPs, IPSPs or ICASPs in accordance with Articles 8 (2), 12 (2), 17 (2) and 21 (2) of Regulation (EU) 2023/1113',
        '4.7.1. Treatment of repeatedly failing PSPs, CASPs, IPSPs or ICASPs in accordance with Articles 8(2), 12(2), 17(2) and 21(2) of Regulation (EU) 2023/1113',
        '4.7.2. Reporting repeatedly failing PSPs, CASPs, IPSPs or ICASPs to the competent authority in accordance with Articles 8(2), 12(2), 17(2) and 21(2) of Regulation (EU) 2023/1113',
        '4.8. Transfers of crypto-assets made from or to self-hosted addresses in accordance with Articles 14(5) and 16(2) of Regulation (EU) 2023/1113',
        '4.8.1. Individually identifying transfers from or to self-hosted addresses in accordance with Articles 14(5) and 16(2) of Regulation (EU) 2023/1113',
        '4.8.2. Identification of a transfer from or to a self-hosted address',
        '4.8.3. Identification of the originator and beneficiary in a transfer from or to a self-hosted address',
        '4.8.4. Transfers above EUR 1 000 and proof of ownership or controllership of a self-hosted address',
        '4.8.5. Mitigating measures to put in place regarding transfers from or to a self-hosted address',
        '4.5. Obligations on the payer’s PSP, payee’s PSP and IPSPs where a transfer is a direct debit',
    ),
    tags=GuidanceTags(
        about="EBA's Travel Rule guidelines: what information must accompany funds and crypto-asset transfers and how PSPs and CASPs (and their supervisors) handle missing data.",
        instruments=("eu-tfr", "eu-amld"),
        firm_types=("bank", "payment-institution", "e-money-institution", "cryptoasset-firm", "competent-authority"),
        topics=("travel-rule", "aml", "reporting", "crypto-asset-services"),
        source_note="Title, contents, Executive Summary, Addressees (para 8: PSPs, IPSPs, CASPs, ICASPs, supervisors) and section 4 headings (4.1-4.7 incl. repeatedly failing providers).",
    ),
)
