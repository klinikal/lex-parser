"""esma75-223375936-6099: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_6099
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-223375936-6099",
    reference="ESMA75-223375936-6099",
    title="Public Statement on the provision of certain crypto-asset services in relation to non-MiCA compliant ARTs and EMTs",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2025-01/ESMA75-223375936-6099_Statement_on_stablecoins.pdf",
    landing_url="https://www.esma.europa.eu/document/public-statement-provision-certain-crypto-asset-services-relation-non-mica-compliant-arts-and",
    published="2025-01-17",
    applies_from=None,
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-22",
    version="Public Statement, 17 January 2025",
    supersedes=(),
    dates_basis="the cover date (17 January 2025); a statement has no application date",
    numbered_paragraphs=0,
    doc_type="statement",
    legal_weight="non_binding",
    layout=scheme_6099.LAYOUT,
    scheme=scheme_6099.SCHEME,
    tags=GuidanceTags(
        about='ESMA January 2025 statement on CASP services in non-MiCA-compliant ARTs and EMTs (stablecoins).',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm',),
        topics=('crypto-asset-services', 'stablecoin'),
        source_note='Full contents list re-read. Statement text (pp 1-2).',
    ),
)
