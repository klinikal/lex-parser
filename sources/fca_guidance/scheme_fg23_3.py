"""How FG23/3 (Finalised non-Handbook guidance on Cryptoasset Financial Promotions, November 2023) prints its structure.

A tagged InDesign finalised guidance in the PS25/12 template: no running head, a page number, chapter-scoped
paragraphs "1.1". Body region: Chapters 1-2, PDF pages 3-19 (printed page numbers equal PDF page numbers).
Not in the region, by declaration: the cover and contents (pp 1-2), Annex 1, the feedback statement on consultation
GC23/1 (pp 20-31, numbered "1." again), and the list of non-confidential respondents (pp 32-33).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=19,
    header_patterns=(),
    has_running_head=False,
    block_starts=True,
    # p10: the bullets of 2.34 and 2.35 are read together, before the "2.35" line's own text
    y_order_pages=(10,),
    footnote_first=1,
    footnote_count=0,
    bold_families=frozenset({"Effra"}),
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (18, False): 5},
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (3 candidates): "PRIN 2A" and "Person B" are two real words; "and/ or" is printed so.
    not_splits=frozenset({"PRIN 2A", "and/ or", "Person B"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 3, 4, 5),
    title_unit_h_levels=(3, 4, 5),
    wrapped_hyphen_rules=True,
)
