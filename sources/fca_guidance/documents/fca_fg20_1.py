"""fca-fg20-1: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_fg20_1
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-fg20-1",
    reference="FG20/1",
    title="FG20/1: Our framework: assessing adequate financial resources",
    doc_type="finalised_guidance",
    pdf_url="https://www.fca.org.uk/publication/finalised-guidance/fg20-1.pdf",
    landing_url="https://www.fca.org.uk/publications/finalised-guidance/our-framework-assessing-adequate-financial-resources",
    # the PDF's cover prints "June 2020"
    published="2020-06-01",
    published_precision="month",
    status="published",
    status_as_of="2026-12-23",
    version="June 2020",
    numbered_paragraphs=0,
    layout=scheme_fg20_1.LAYOUT,
    scheme=scheme_fg20_1.SCHEME,
    not_modelled=(
        "the cover and contents (p1)",
        "Annexes 1-4 (pp 28-35): the feedback statement and cost benefit analysis, the list of respondents, the legal statements and the abbreviations",
    ),
    tags=GuidanceTags(
        about='FCA guidance on how firms should assess whether their financial resources are adequate.',
        instruments=("uk-fsma-2000",),
        firm_types=("all-regulated-firms",),
        topics=("prudential",),
        source_note='Title, foreword and chapters 1-3 of the PDF.',
    ),
)

# Chapter 3's six subject areas print as "1. Financial resources" ...: headings, not a list
LANDING = dict(declared_lists=("no served unit:1.",))

# the first top-level section is the Foreword: front matter by title (common/sections.py _BOUNDARY)
KNOWN_BLIND = {"drop first": "the first top-level section is the Foreword, front matter by title (_BOUNDARY)",
               "rename first": "as above"}
