"""esma75-113276571-1710: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1710
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-113276571-1710",
    reference="ESMA75-113276571-1710",
    title="Public Statement: ESMA calls on unauthorised crypto-asset service providers to wind down orderly, while also safeguarding clients’ interests, as MiCA transitional period ends",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2026-06/ESMA75-113276571-1710_Public_Statement_MiCA_transitional_period_ends.pdf",
    landing_url="https://www.esma.europa.eu/document/esma-public-statement-end-mica-transitional-period",
    published="2026-06-23",
    applies_from=None,
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-22",
    version="Public Statement, 23 June 2026",
    supersedes=(),
    dates_basis="the cover date; a statement has no application date",
    numbered_paragraphs=0,
    doc_type="statement",
    legal_weight="non_binding",
    layout=scheme_1710.LAYOUT,
    scheme=scheme_1710.SCHEME,
    tags=GuidanceTags(
        about='ESMA June 2026 statement telling unauthorised CASPs how to wind down orderly as the MiCA transitional period ends.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm',),
        topics=("transitional-regime", "authorisation"),
        source_note='Statement text (pp 1-2).',
    ),
)
