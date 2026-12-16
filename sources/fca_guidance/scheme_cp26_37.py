"""How CP26/37 (Senior Managers & Certification Regime Review: Phase 2, October 2026) prints its structure.

A tagged InDesign consultation paper in the CP26/36 template (heading colours `#691547` / `#8d5575`): no running head
(only a page number), a margin marker "1.1" per chapter-scoped paragraph. Body region: Chapters 1-7, PDF pages 3-40.
Not in the region, by declaration: the cover and contents (pp 1-2); Annex 1 (pp 41-42, the questions again, which are
served in chapters 3-5 as text); Annex 2, the cost benefit analysis (pp 43-59); Annex 3, the analytical tables (pp
60-66); Annex 4, the compatibility statement (pp 67-71); Annex 5, the abbreviations (pp 72-73); and Appendix 1, the
draft Handbook text (pp 74-429, its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=40,
    header_patterns=(),
    has_running_head=False,
    footnote_first=1,
    footnote_count=0,
    block_starts=True,
    # reviewed against the PDF (1 candidate): "PR A" is two real tokens (a prescribed responsibility and its letter), not a kerning split
    not_splits=frozenset({"PR A"}),
    # p4: Table 1's left cell ("Senior Managers" / "Regime") is a vertically-centred label beside a tall bullet cell; read by
    # row its second line is spliced into the middle of the first row, so it is read in poppler's own block order
    block_order_pages=(4,),
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5},
    heading_colours=frozenset({"#691547", "#8d5575"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    title_unit_levels=(1, 3, 4, 5),
    closing_blocks=True,
)
