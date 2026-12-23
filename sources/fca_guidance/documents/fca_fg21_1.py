"""fca-fg21-1: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg21_1
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg21-1",
    reference="FG21/1",
    title="FG21/1: Guidance for firms on the fair treatment of vulnerable customers",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg21-1.pdf",
    landing_url="https://www.fca.org.uk/publications/finalised-guidance/guidance-firms-fair-treatment-vulnerable-customers",
    # the PDF's cover prints "February 2021"
    published="2021-02-01",
    published_precision="month",
    status="published",
    status_as_of="2026-12-23",
    version="February 2021",
    numbered_paragraphs=228,
    layout=scheme_fg21_1.LAYOUT,
    scheme=scheme_fg21_1.SCHEME,
    not_modelled=(
        "the cover and contents (pp 1-2)",
        "the back cover (p57)",
        "the labels printed round the cycle in Figure 1 (p4: Develop, Monitor, Analyse, Learn) and along the slopes of "
        "Figure 2 (p12: More likely to have differentiated needs; Vulnerability/Risk of harm)",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how firms should identify and treat vulnerable customers fairly.',
        instruments=("uk-fsma-2000",),
        firm_types=("all-regulated-firms",),
        topics=("consumer-duty", "conduct-of-business"),
        source_note='Title and chapters 1-5 of the PDF.',
    ),
)

LANDING = dict()

# the running head's "Search" button label, on every page: poppler reads it, pypdf does not
FURNITURE_NOT_IN_PYPDF = ("Search",)

# the last top-level section is Appendix 2: back matter by title (common/sections.py _BOUNDARY_START)
KNOWN_BLIND = {"drop last": "the last top-level section is Appendix 2, back matter by title (_BOUNDARY_START)"}
