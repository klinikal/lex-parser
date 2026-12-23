"""fca-fg26-10: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg26_10
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg26-10",
    reference="FG26/10",
    title="FG26/10: Non-Handbook guidance on CRYPTOPRU 7: Overall risk assessment for CRYPTOPRU firms",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg26-10.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    # the PDF's cover prints "September 2026" (the vetted list gives 30 September)
    published="2026-09-01",
    published_precision="month",
    published_source="https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime",
    applies_from="2027-10-25",
    applies_note="The guidance comes into force on 25 October 2027 (paragraph 1.7).",
    status="published",
    status_as_of="2026-12-23",
    version="September 2026",
    numbered_paragraphs=62,
    layout=scheme_fg26_10.LAYOUT,
    scheme=scheme_fg26_10.SCHEME,
    # No outline and no contents page: the printed headings, read off the PDF (poppler's text, by a test).
    declared_sections=(
        '1 Introduction',
        '2 CRYPTOPRU 7.2: Overall risk assessment: risk identification, stress testing, recovery actions and wind-down planning.',
        'This section refers to CRYPTOPRU 7.2.1R (2) Risk Appetite',
        'This section refers to CRYPTOPRU 7.2.1R (3) risk mitigation',
        'This section refers to CRYPTOPRU 7.2.1R (4) Forward-looking basis of assessment',
        'This section refers to CRYPTOPRU 7.2.1R (5) Severe but plausible stresses',
        'Using stress testing to assess threshold requirements',
        'Using stress testing to assess resources held above threshold requirements',
        'Using reverse stress testing to support recovery and wind-down planning',
        'Design and use of stress testing and scenario analysis',
        'Reverse stress test',
        'This section refers to CRYPTOPRU 7.2.3R recovery actions',
        'This section refers to CRYPTOPRU 7.2.6R wind-down planning',
        '3 CRYPTOPRU 7.3: Overall risk assessment: own funds',
        'This section refers to CRYPTOPRU 7.3.2G own funds',
        'This section refers to CRYPTOPRU 7.3.3R own funds threshold requirement',
        '4. CRYPTOPRU 7.4: Overall risk assessment: liquid assets',
        'This section refers to CRYPTOPRU 7.4.2R Liquid Assets',
        'This section refers to CRYPTOPRU 7.4.3R funding profile',
        'This section refers to CRYPTOPRU 7.4.8R liquid asset threshold requirement',
        'This section refers to CRYPTOPRU 7.4.9R non-core liquid assets',
        'This section refers to CRYPTOPRU 7.4.10R Assets in the firm’s name but belonging to a client and encumbered assets',
        'This section refers to CRYPTOPRU 7.4.11R Applying haircuts to the value of non-core liquid assets',
        '5. CRYPTOPRU 7.5: Overall risk assessment: review and document',
        'This section refers to CRYPTOPRU 7.5.1R Overall Risk Assessment: Content',
        'This section refers to CRYPTOPRU 7.5.2R governing body',
        '6. CRYPTOPRU 7.6 Overall risk assessment: firms forming part of a group',
        'This section refers to CRYPTOPRU 7.6R group risk',
    ),
    not_modelled=(
        "the cover block at the top of page 1 and the 'FCA Official' marking at the top of pages 2-19",
        "pages 20-28: the feedback statement on consultation GC26/5 (Annex 1) and the list of respondents (Annex 2)",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how cryptoasset firms under CRYPTOPRU should carry out the overall risk assessment.',
        instruments=("uk-cryptoassets-regs-2026",),
        firm_types=("cryptoasset-firm",),
        topics=("prudential",),
        source_note='Title and chapters 1-6 of the PDF.',
    ),
)

# chapters 4-6 print their number with a full stop ("4. CRYPTOPRU 7.4: ..."): chapter headings, not a list
LANDING = dict(declared_lists=("no served unit:4.",))
