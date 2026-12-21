"""esma75-113276571-1631: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1631
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-113276571-1631",
    reference="ESMA75-113276571-1631",
    title="ESMA Statement on MiCA Transitional Measures",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2025-12/ESMA75-113276571-1631_Statement_on_end_of_MiCA_transitional_periods.pdf",
    landing_url="https://www.esma.europa.eu/sites/default/files/2025-12/ESMA75-113276571-1631_Statement_on_end_of_MiCA_transitional_periods.pdf",  # ASSUMPTION: no landing page found by search; the PDF URL stands in
    published="2025-12-04",
    applies_from=None,
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-22",
    version="ESMA Statement, 4 December 2025",
    supersedes=(),
    dates_basis="the cover date; a statement has no application date",
    numbered_paragraphs=0,
    doc_type="statement",
    legal_weight="non_binding",
    layout=scheme_1631.LAYOUT,
    scheme=scheme_1631.SCHEME,
    tags=GuidanceTags(
        about='ESMA December 2025 statement on the end of MiCA transitional periods for CASPs.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('transitional-regime', 'authorisation'),
        source_note='Full contents list re-read. Statement text (pp 1-2).',
    ),
)
