"""fca-ps21-3: one document of the registry (see documents/__init__.py)."""

from sources.fca_guidance import scheme_ps21_3
from common.guidance_tags import GuidanceTags
from sources.fca_guidance.documents._model import GuidanceDocument

DOCUMENT = GuidanceDocument(
    slug="fca-ps21-3",
    reference="PS21/3",
    title="PS21/3: Building operational resilience: Feedback to CP19/32 and final rules",
    doc_type="policy_statement",
    pdf_url="https://www.fca.org.uk/publication/policy/ps21-3-operational-resilience.pdf",
    landing_url="https://www.fca.org.uk/publications/policy-statements/ps21-3-building-operational-resilience",
    # the PDF prints "March 2021"; the page says "First published: 29/03/2021" (read 2026-11-22)
    published="2021-03-29",
    published_precision="day",
    published_source="https://www.fca.org.uk/publications/policy-statements/ps21-3-building-operational-resilience",
    applies_from="2022-03-31",
    applies_note="The final rules and guidance come into force on 31 March 2022 (PS21/3 1.31); firms must be able to "
                 "remain within impact tolerances by 31 March 2025 at the latest (Chapters 4 and 5).",
    # "published", not "in_force": the operative text is the made rules in Appendix 1, which are not served; what is
    # served is the FCA's explanation of them
    status="published",
    status_as_of="2026-11-22",
    version="March 2021",
    numbered_paragraphs=121,
    layout=scheme_ps21_3.LAYOUT,
    scheme=scheme_ps21_3.SCHEME,
    not_modelled=(
        "cover and contents (pp 1-2)",
        "Annex 1 List of non-confidential respondents (pp 48-49)",
        "Annex 2 Examples of relevant existing FCA requirements (pp 50-55)",
        "Annex 3 Abbreviations used in this paper (pp 56-57)",
        "Appendix 1 Made rules (legal instrument) (pp 58-76)",
    ),
    tags=GuidanceTags(
        about='FCA final rules on operational resilience: important business services and impact tolerances, for banks, building societies, investment firms, insurers, payment and e-money firms.',
        instruments=("fca-sysc",),
        firm_types=("insurer", "bank", "investment-firm", "payment-institution", "e-money-institution"),
        topics=("operational-resilience",),
        source_note="Ch 1 'Who this applies to' (banks, building societies, designated investment firms, insurers, RIEs) and summary.",
    ),
)

# not closing paragraphs: the wrapped last lines of a bullet (pp 21, 30); compared on the first entry's length (18 characters)
UNSPLIT_CLOSING = [(21, "simultaneously due"), (30, "deliver a service.")]

# declared position-order pages the order check cannot see: p5's difference is not a pure move of words (it is proved wrong
# without the declaration by test_ps21_3.py::test_p5_bullets_stay_with_paragraph_1_15)
Y_ORDER_NOT_SEEN = {5: "poppler reads the 1.16 line before the last three bullets of 1.15"}
