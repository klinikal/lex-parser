"""fca-letter-2024-03-05-aml-controls: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_letter_2024_03_05_aml_controls
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-letter-2024-03-05-aml-controls",
    reference="Dear CEO letter 5 March 2024: anti-money laundering control failings",
    title="Dear CEO Letter: Action needed in response to common control failings identified in anti-money laundering frameworks",
    doc_type="dear_ceo_letter",
    pdf_url="https://www.fca.org.uk/publication/correspondence/dear-ceo-letter-action-response-common-control-failings-anti-money-laundering-frameworks.pdf",
    # the letter has no page of its own that could be opened (the guessed publications/correspondence pages return 404)
    landing_url="https://www.fca.org.uk/publication/correspondence/dear-ceo-letter-action-response-common-control-failings-anti-money-laundering-frameworks.pdf",
    published="2024-03-05",
    published_precision="day",
    status="published",
    status_as_of="2026-12-23",
    version="Letter of 5 March 2024",
    numbered_paragraphs=0,
    layout=scheme_letter_2024_03_05_aml_controls.LAYOUT,
    scheme=scheme_letter_2024_03_05_aml_controls.SCHEME,
    not_modelled=(
        "the letterhead (an image), the date, the e-mail line and the salutation on p1, and the closing on p3",
    ),
    # the letter has no outline and no contents page: its printed headings (bold; the underlined ones in Appendix A)
    declared_sections=(
        "Action needed in response to common control failings identified in anti-money laundering frameworks",
        "Actions you need to take",
        "APPENDIX A - COMMON CONTROL FAILINGS",
        "1. Business Model",
        "Discrepancies between firms’ registered and actual activities",
        "Lack of Financial Crime controls to keep pace with business growth",
        "2. Risk Assessment",
        "Business Wide Risk Assessments (BWRA)",
        "Customer Risk Assessments (CRA)",
        "3. Due Diligence, Ongoing Monitoring, and Policies and Procedures",
        "4. Governance, Management Information and Training",
        "Lack of resources for Financial Crime",
        "Inadequate training",
        "Absence of a clear audit trail for Financial Crime related decision-making",
    ),
    tags=GuidanceTags(
        # written for Annex 1 financial institutions (registered under the MLRs, not authorised persons), a group the
        # vocabulary has no firm type for; the letter's own scope is in `about`, and no firm type is claimed by reading across
        about='FCA letter of 5 March 2024 to the chief executives of Annex 1 financial institutions (registered under the MLRs, not authorised) on common anti-money laundering control failings, with the failings listed in Appendix A.',
        instruments=("uk-mlrs-2017",),
        firm_types=(),
        topics=("aml", "customer-due-diligence", "governance"),
        source_note='Letter text and Appendix A headings.',
    ),
)

# the appendix's four numbered parts "1." to "4." are headings (a numbered heading rule), not a list served as units
LANDING = dict(declared_lists=("no served unit:1.",))
