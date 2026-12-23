"""fca-fg23-3: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg23_3
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg23-3",
    reference="FG23/3",
    title="FG23/3: Finalised non-Handbook guidance on Cryptoasset Financial Promotions",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg23-3.pdf",
    # the policy statement's page announces FG23/3 ("now published") and links the PDF
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps23-6-financial-promotion-rules-cryptoassets",
    # the PDF's cover prints "November 2023"
    published="2023-11-01",
    published_precision="month",
    status="published",
    status_as_of="2026-12-23",
    version="November 2023",
    numbered_paragraphs=87,
    layout=scheme_fg23_3.LAYOUT,
    scheme=scheme_fg23_3.SCHEME,
    not_modelled=(
        "the cover and contents (pp 1-2)",
        "the running head ('Financial Conduct Authority / Finalised non-handbook guidance'), which is drawn as artwork and has no text layer",
        "Annex 1: the feedback statement on consultation GC23/1 (pp 20-31) and the list of non-confidential respondents (pp 32-33)",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how firms should make cryptoasset financial promotions fair, clear and not misleading.',
        instruments=("uk-fsma-2000",),
        firm_types=("cryptoasset-firm",),
        topics=("conduct-of-business", "consumer-duty"),
        source_note='Title and chapters 1-2 of the PDF.',
    ),
)

LANDING = dict()
