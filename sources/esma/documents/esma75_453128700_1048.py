"""esma75-453128700-1048: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1048
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-453128700-1048",
    reference="ESMA75-453128700-1048",
    title="Opinion to support the convergent application of MiCA",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2024-07/"
        "ESMA75-453128700-1048_Opinion_on_broker_models.pdf"
    ),
    landing_url="https://www.esma.europa.eu/document/opinion-convergent-application-mica-broker-models",
    published="2024-07-31",  # cover date
    applies_from="2024-07-31",  # an Opinion is effective when issued
    compliance_deadline=None,
    status="in_force",
    status_as_of="2026-11-21",
    version="Opinion, 31 July 2024",
    supersedes=(),
    dates_basis="inferred: the PDF does not say when the Opinion takes effect; applies_from is its cover (publication) date, on the reading that an Opinion under Article 29(1)(a) of the ESMA Regulation is effective when issued. The landing_url is an assumption (the PDF is the source)",
    numbered_paragraphs=42,
    layout=scheme_1048.LAYOUT,
    scheme=scheme_1048.SCHEME,
    doc_type="opinion",
    legal_weight="non_binding",
    tags=GuidanceTags(
        about='ESMA July 2024 opinion on convergent MiCA supervision, esp. multifunction crypto-asset intermediaries and trading platforms; for regulators.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('authorisation', 'governance'),
        source_note='Full contents list re-read. Opinion legal basis and background (pp 1-2).',
    ),
)
