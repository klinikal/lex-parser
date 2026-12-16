"""How CP26/36 (Cryptoasset Perimeter Guidance, October 2026) prints its structure.

A tagged InDesign consultation paper in the CP26/38 template: no running head (only a page number), a margin marker
"1.1" per chapter-scoped paragraph. Body region: Chapters 1-7, PDF pages 3-14. Not in the region, by declaration: the
contents (p2); Annex 1 (pp 15-16, the questions again, which are served in chapters 2-6 as text); Annexes 2-4 (pp 17-23:
cost benefit analysis, compatibility statement, abbreviations); and Appendix 1 (pp 24-61, the draft Handbook text).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=14,
    header_patterns=(),
    has_running_head=False,
    footnote_first=1,
    footnote_count=0,
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4},
    heading_colours=frozenset({"#701b45", "#945374"}),
    # reviewed against the PDF: "with" and the acronym "UK", not a kerning split
    not_splits=frozenset({"with UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    title_unit_levels=(1, 3, 4),
    closing_blocks=True,
)
