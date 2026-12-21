"""esma35-43-3006: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_3006
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-43-3006",
    reference="ESMA35-43-3006",
    title="Guidelines on certain aspects of the MiFID II appropriateness and execution-only requirements",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/library/"
        "esma35-43-3006_gls_on_certain_aspects_of_the_mifid_ii_appropriateness_and_execution-only_requirements_en.pdf"
    ),
    landing_url=(
        "https://www.esma.europa.eu/document/"
        "guidelines-certain-aspects-mifid-ii-appropriateness-and-execution-only-requirements"
    ),
    published="2022-04-12",  # cover date and PDF creation date
    applies_from="2022-10-12",  # ASSUMPTION: para 3, six months from publication in all EU languages
    compliance_deadline="2022-06-12",  # ASSUMPTION: para 8, two months from publication in all languages
    status="in_force",
    status_as_of="2026-11-22",
    version="Guidelines, 12 April 2022",
    supersedes=(),
    dates_basis=(
        "inferred: para 3 (six months) and para 8 (two months) run from publication in all EU official "
        "languages; the cover is dated 12 April 2022 and the translations' date has not been confirmed "
        "(their Last-Modified, 23 January 2023, is a bulk re-upload and not evidence of it), so both dates "
        "assume the cover date"
    ),
    numbered_paragraphs=96,
    layout=scheme_3006.LAYOUT,
    scheme=scheme_3006.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on MiFID II appropriateness and execution-only requirements; for investment firms and national regulators.',
        instruments=('eu-mifid2',),
        firm_types=('investment-firm', 'competent-authority'),
        topics=('conduct-of-business',),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
