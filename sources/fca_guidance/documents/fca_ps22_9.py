"""fca-ps22-9: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps22_9
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps22-9",
    reference="PS22/9",
    title="PS22/9: A new Consumer Duty: Feedback to CP21/36 and final rules",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps22-9.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps22-9-new-consumer-duty",
    # the PDF prints "July 2022"; the page says "First published: 27/07/2022" (read 2026-11-22)
    published="2022-07-27",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps22-9-new-consumer-duty",
    applies_from="2023-07-31",
    applies_note="The final rules come into force on 31 July 2023 for new and existing products and services open to sale or "
                 "renewal and on 31 July 2024 for closed products and services (PS22/9 1.34, 1.57; Chapter 12). In force on both dates.",
    # "published", not "in_force": the operative text is the made rules in Appendix 1, which are not served; what is
    # served is the FCA's explanation of them
    status="published",
    status_as_of="2026-11-22",
    version="July 2022",
    numbered_paragraphs=268,
    layout=scheme_ps22_9.LAYOUT,
    scheme=scheme_ps22_9.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 List of non-confidential respondents to CP21/36 (pp 86-89)",
        "Annex 2 Abbreviations used in this paper (pp 90-91)",
        "Appendix 1 Made rules (legal instrument) (pp 92-161)",
    ),
    tags=GuidanceTags(
        about='FCA final rules introducing the Consumer Duty for retail customers.',
        instruments=("uk-fsma-2000",),
        firm_types=("all-regulated-firms",),
        topics=("consumer-duty", "conduct-of-business", "product-governance", "governance"),
        source_note="Title, ch 1 summary and 'who this applies to'.",
    ),
)
