"""esma35-43-3448: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme as scheme_3448
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma35-43-3448",
    reference="ESMA35-43-3448",
    title="Guidelines on MiFID II product governance requirements",
    pdf_url="https://www.esma.europa.eu/sites/default/files/2023-08/ESMA35-43-3448_Guidelines_on_product_governance.pdf",
    landing_url="https://www.esma.europa.eu/document/guidelines-mifid-ii-product-governance-requirements-0",
    # The PDF is dated 03/08/2023 on its cover and was created 3 Aug 2023.
    published="2023-08-03",
    # ASSUMPTION: the guidelines apply "two months from the date of publication ... in all EU official
    # languages" (para 3); ESMA's own page gives no date. The Slovak NBS records the previous guidelines
    # (ESMA35-43-620) ceasing on 3.10.2023, i.e. translations published 3 August 2023. Verify before ship.
    applies_from="2023-10-03",
    # ASSUMPTION: paras 7-8 give the same two-month period for the notification. Verify before ship.
    compliance_deadline="2023-10-03",
    status="in_force",
    status_as_of="2026-11-21",
    version="Guidelines, 3 August 2023",
    supersedes=("ESMA35-43-620",),
    dates_basis=(
        "inferred: paras 3 and 7-8 set both dates at two months after publication in all EU official "
        "languages; ESMA's page gives no date; the Slovak NBS records ESMA35-43-620 ceasing on 3.10.2023"
    ),
    numbered_paragraphs=96,
    layout=scheme_3448.LAYOUT,
    scheme=scheme_3448.SCHEME,
    tags=GuidanceTags(
        about='ESMA guidelines on MiFID II product governance; for firms making or distributing products, and regulators.',
        instruments=('eu-mifid2',),
        firm_types=('investment-firm', 'competent-authority'),
        topics=("product-governance",),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list (Arts 16(3), 16(6), 24(2) MiFID II).',
    ),
)
