"""esma75-113276571-1742: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_1742
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma75-113276571-1742",
    reference="ESMA75-113276571-1742",
    title=(
        "Opinion on the provision of crypto asset services in relation to non-MiCA-compliant "
        "asset-referenced tokens and e-money tokens"
    ),
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2026-10/"
        "ESMA75-113276571-1742_Opinion_on_the_provision_of_crypto_asset_services_in_relation_to_non-MiCA-"
        "compliant_asset-referenced_tokens_and_e-money_tokens.pdf"
    ),
    landing_url=(
        "https://www.esma.europa.eu/document/"
        "opinion-provision-crypto-asset-services-relation-non-mica-compliant-asset-referenced-tokens-and-e-money"
    ),
    published="2026-10-08",  # cover date
    applies_from="2026-10-08",  # an Opinion is effective when issued
    compliance_deadline=None,  # no notification; remediation "no later than three months following publication" (para 27)
    status="in_force",
    status_as_of="2026-11-21",
    version="Opinion, 8 October 2026",
    supersedes=(),
    dates_basis="inferred: the PDF does not say when the Opinion takes effect; applies_from is its cover (publication) date, on the reading that an Opinion under Article 29(1)(a) of the ESMA Regulation is effective when issued. Para 27 sets remediation within three months of publication",
    numbered_paragraphs=28,
    layout=scheme_1742.LAYOUT,
    scheme=scheme_1742.SCHEME,
    doc_type="opinion",
    legal_weight="non_binding",
    tags=GuidanceTags(
        about='ESMA October 2026 opinion on crypto services for non-MiCA-compliant asset-referenced and e-money tokens; for regulators and CASPs.',
        instruments=('eu-mica',),
        firm_types=('cryptoasset-firm', 'competent-authority'),
        topics=('crypto-asset-services', 'stablecoin'),
        source_note='Full contents list re-read. Opinion intro, legal basis and background (pp 1-2).',
    ),
)
