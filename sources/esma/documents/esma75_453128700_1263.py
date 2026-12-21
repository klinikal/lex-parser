"""esma75-453128700-1263: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1263
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-453128700-1263",
    reference="ESMA75-453128700-1263",
    title="Supervisory Briefing: Authorisation of CASPs under MiCA",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2025-01/ESMA75-453128700-1263_Supervisory_Briefing_on_Authorisation_of_CASPs.pdf",
    landing_url="https://www.esma.europa.eu/sites/default/files/2025-01/ESMA75-453128700-1263_Supervisory_Briefing_on_Authorisation_of_CASPs.pdf",  # ASSUMPTION: no landing page found by search; the PDF URL stands in
    published="2025-01-31",
    applies_from=None,
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-22",
    version="Supervisory Briefing (shortened public version), 31 January 2025",
    supersedes=(),
    dates_basis="the cover date; a supervisory briefing has no application date",
    numbered_paragraphs=0,
    doc_type="supervisory_briefing",
    legal_weight="non_binding",
    layout=scheme_1263.LAYOUT,
    scheme=scheme_1263.SCHEME,
    tags=GuidanceTags(
        about='ESMA supervisory briefing for regulators on authorising CASPs under MiCA: risk, substance, governance and outsourcing.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('authorisation', 'governance', 'outsourcing'),
        source_note='Full contents list re-read. Title page and contents list (risk-based approach, substance and governance, outsourcing).',
    ),
)
