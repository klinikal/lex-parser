"""esma75-453128700-1396: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1396
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-453128700-1396",
    reference="ESMA75-453128700-1396",
    title="ESMA Statement on MiCA Transitional Measures",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2024-12/ESMA75-453128700-1396_Statement_on_MiCA_transitional_measures.pdf",
    landing_url="https://www.esma.europa.eu/sites/default/files/2024-12/ESMA75-453128700-1396_Statement_on_MiCA_transitional_measures.pdf",  # ASSUMPTION: no landing page found by search; the PDF URL stands in
    published="2024-12-17",
    applies_from=None,
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-22",
    version="ESMA Statement, 17 December 2024",
    supersedes=(),
    dates_basis="the cover date; a statement has no application date",
    numbered_paragraphs=0,
    doc_type="statement",
    legal_weight="non_binding",
    layout=scheme_1396.LAYOUT,
    scheme=scheme_1396.SCHEME,
    tags=GuidanceTags(
        about='ESMA December 2024 statement on MiCA transitional measures for CASPs, which differ by Member State.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm',),
        topics=("transitional-regime",),
        source_note='Statement text (p 1).',
    ),
)
