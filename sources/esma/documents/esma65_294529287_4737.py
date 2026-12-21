"""esma65-294529287-4737: one document of the registry (see documents/__init__.py)."""

from sources.esma import scheme_4737
from common.guidance_tags import GuidanceTags
from sources.esma.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="esma65-294529287-4737",
    reference="ESMA65-294529287-4737",
    title="Guidelines on outsourcing to cloud service providers (revised)",
    pdf_url=(
        "https://www.esma.europa.eu/sites/default/files/2025-09/"
        "ESMA65-294529287-4737_Guidelines_on_outsourcing_to_cloud_service_providers.pdf"
    ),
    landing_url=(
        "https://www.esma.europa.eu/document/guidelines-outsourcing-cloud-service-providers"
    ),
    published="2025-09-30",  # cover date; the PDF's Last-Modified is the same day
    applies_from="2025-09-30",  # para 3: from the date of publication in all EU languages (cover date, translations 30 Sep 2025)
    compliance_deadline="2025-11-30",  # ASSUMPTION: para 8, two months from publication in all languages
    status="in_force",
    status_as_of="2026-11-22",
    version="Guidelines, 30 September 2025 (revised; DORA financial entities drop out, depositaries of AIFs and UCITS remain)",
    supersedes=("ESMA50-164-4285",),
    dates_basis=(
        "inferred from the cover date (30 September 2025) and para 3 (from publication in all EU official "
        "languages) and para 8 (two months); the PDF's Last-Modified is the same day, the landing page was not "
        "checked for the translations' date"
    ),
    numbered_paragraphs=48,
    layout=scheme_4737.LAYOUT,
    scheme=scheme_4737.SCHEME,
    # the references and abbreviations/definitions tables: poppler reads them column by column
    poppler_table_blocks=(("ESMA Regulation", "95/46/EC", False), ("function means", "UCITS”).", False)),
    tags=GuidanceTags(
        about='ESMA guidelines on outsourcing to cloud providers, for AIF and UCITS depositaries outside DORA, and regulators.',
        instruments=("eu-aifmd", "eu-ucits"),
        firm_types=("depositary", "competent-authority"),
        topics=('outsourcing', 'ict-risk', 'governance'),
        source_note='Full contents list re-read. Title, Scope (Who/What), contents list.',
    ),
)
