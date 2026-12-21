"""esma35-43-3172: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_3172
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-43-3172",
    reference="ESMA35-43-3172",
    title="Guidelines on certain aspects of the MiFID II suitability requirements",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2023-04/"
        "ESMA35-43-3172_Guidelines_on_certain_aspects_of_the_MiFID_II_suitability_requirements.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/guidelines-certain-aspects-mifid-ii-suitability-requirements",
    published="2023-04-03",  # cover date; the report is dated 23 September 2022
    applies_from="2023-10-03",  # ASSUMPTION: para 4, six months from publication in all EU languages
    compliance_deadline="2023-06-03",  # ASSUMPTION: para 9, two months from publication in all languages
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 3 April 2023 (revised; replaces ESMA35-43-1163)",
    supersedes=("ESMA35-43-1163",),
    dates_basis=(
        "inferred: para 4 (six months) and para 9 (two months) run from publication in all EU official "
        "languages; the cover is dated 3 April 2023 and the translations' date has not been confirmed, so "
        "both dates assume the same day"
    ),
    numbered_paragraphs=112,
    layout=scheme_3172.LAYOUT,
    scheme=scheme_3172.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on MiFID II suitability requirements; for investment firms and national regulators.',
        instruments=('eu-mifid2',),
        firm_types=('investment-firm', 'competent-authority'),
        topics=('suitability', 'conduct-of-business'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
