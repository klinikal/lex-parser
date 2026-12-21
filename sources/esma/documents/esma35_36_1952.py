"""esma35-36-1952: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1952
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-36-1952",
    reference="ESMA35-36-1952",
    title="Guidelines on certain aspects of the MiFID II compliance function requirements",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/library/"
        "guidelines_on_certain_aspects_of_mifid_ii_compliance_function_requirements.pdf"
    ),
    landing_url=(
        "https://www.esma.europa.eu/document/"
        "guidelines-certain-aspects-mifid-ii-compliance-function-requirements"
    ),
    published="2021-04-06",  # cover date and PDF creation date (the final report ESMA35-36-1946 is dated 5 June 2020)
    applies_from="2021-06-06",  # ASSUMPTION: para 3, two months from publication in all EU languages
    compliance_deadline="2021-06-06",  # ASSUMPTION: para 9, two months from publication in all languages
    status="in_force",
    status_as_of="2026-11-22",
    version="Guidelines, 6 April 2021",
    supersedes=(),
    dates_basis=(
        "inferred: para 3 and para 9 (two months) run from publication in all EU official languages; the "
        "cover is dated 6 April 2021 and the translations' date has not been confirmed (their Last-Modified, "
        "23 January 2023, is a bulk re-upload and not evidence of it), so both dates assume the cover date. "
        "The targets list gives 5 August 2020 for the original English text; that is not in this PDF"
    ),
    numbered_paragraphs=92,
    layout=scheme_1952.LAYOUT,
    scheme=scheme_1952.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on the MiFID II compliance function; for investment firms and national regulators.',
        instruments=('eu-mifid2',),
        firm_types=('investment-firm', 'competent-authority'),
        topics=('governance', 'conduct-of-business'),
        source_note='Full contents list re-read. Title, Scope (Who/What/When, paras 1-4), contents list.',
    ),
)
