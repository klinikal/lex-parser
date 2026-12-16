# Fixture: EBA/GL/2022/15

`EBA-GL-2022-15.pdf` is the English Final Report on the EBA Guidelines on the
use of Remote Customer Onboarding Solutions (EBA/GL/2022/15, 22 November
2022), published by the European Banking Authority.

Source: https://www.eba.europa.eu/ (Guidelines on the use of Remote Customer
Onboarding Solutions under Article 13(1) of Directive (EU) 2015/849).

Reproduction is authorised provided the source is acknowledged (EBA legal
notice, section 3). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# Fixture: EBA/GL/2019/02

`EBA-GL-2019-02.pdf` is the English Final Report on the EBA Guidelines on
outsourcing arrangements (EBA/GL/2019/02, 25 February 2019), published by the
European Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/documents/10180/2551996/38c80601-f5d7-4855-8ba3-702423665479/EBA%20revised%20Guidelines%20on%20outsourcing%20arrangements.pdf

Reproduction is authorised provided the source is acknowledged (EBA legal
notice). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# `*.poppler-words.txt`

For each fixture, the unique lower-case words (letters or digits) that poppler's
`pdftotext` reads from the guideline's body pages, written by
`scripts/diff_guidance_vs_poppler.py <slug> --write-vocab <file>`. They are the
independent reference for `common/tests/test_guidance_documents.py` (the vocabulary check): a word cut in two
by kerning ("acti ons") leaves fragments poppler never prints.

# `*.poppler-sequence.txt`

For each fixture, poppler's token SEQUENCE for the body pages with only the
declared exclusions removed (running header, page number, footnote blocks,
printed headings), written by
`scripts/diff_guidance_vs_poppler.py <slug> --write-sequence <file>`. Used by
`common/tests/test_guidance_documents.py` (the sequence check), which aligns the served text to it in order.

# Fixture: EBA/GL/2021/05

`EBA-GL-2021-05.pdf` is the English Final Report on the EBA Guidelines on
internal governance under Directive 2013/36/EU (EBA/GL/2021/05, 2 July 2021),
published by the European Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/document_library/Publications/Guidelines/2021/1016721/Final%20report%20on%20Guidelines%20on%20internal%20governance%20under%20CRD.pdf

Reproduction is authorised provided the source is acknowledged (EBA legal
notice). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# Fixture: EBA/GL/2017/11

`EBA-GL-2017-11.pdf` is the English Final Report on the EBA Guidelines on
internal governance under Directive 2013/36/EU (EBA/GL/2017/11, 26 September
2017; repealed by EBA/GL/2021/05), published by the European Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/documents/10180/1972987/eb859955-614a-4afb-bdcd-aaa664994889/Final%20Guidelines%20on%20Internal%20Governance%20(EBA-GL-2017-11).pdf

Reproduction is authorised provided the source is acknowledged (EBA legal
notice). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# Fixture: EBA/GL/2024/01

`EBA-GL-2024-01.pdf` is the English Final Report on the EBA Guidelines amending
Guidelines EBA/GL/2021/02 (the ML/TF risk factors guidelines), EBA/GL/2024/01,
16 January 2024, published by the European Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/2024-01/a3e89f4f-fbf3-4bd6-9e07-35f3243555b3/Final%20Amending%20%20Guidelines%20on%20MLTF%20Risk%20Factors.pdf

Reproduction is authorised provided the source is acknowledged (EBA legal
notice). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# Fixture: EBA/GL/2021/02

`EBA-GL-2021-02.pdf` is the EBA's official consolidated version of EBA/GL/2021/02
(the ML/TF risk factors guidelines, amended by EBA/GL/2023/03, 3 October 2023),
published by the European Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/document_library/Publications/Guidelines/2023/EBA-GL-2023-03/1061654/Guidelines%20ML%20TF%20Risk%20Factors_conslidated.pdf.pdf

Reproduction is authorised provided the source is acknowledged (EBA legal
notice). This file is the EBA's own publication, unmodified;
© European Banking Authority.

# Fixture: EBA/GL/2019/04

`EBA-GL-2019-04.pdf` is the EBA's consolidated version of the Guidelines on ICT and security risk
management (EBA/GL/2019/04, as amended by EBA/GL/2025/02), 19 May 2026, published by the European
Banking Authority.

Source: https://www.eba.europa.eu/sites/default/files/2026-05/c8fb6168-0aef-42f6-8da9-114a8baf21b9/Consolidated%20version%20of%20EBA%20ameding%20Guidelines%20on%20ICT%20and%20security%20risk%20management.pdf

Reproduction is authorised provided the source is acknowledged (EBA legal notice). This file is the
EBA's own publication, unmodified; © European Banking Authority.
