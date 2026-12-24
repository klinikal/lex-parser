"""How CP26/38 (Financial Crime Guide updates, October 2026) prints its structure.

A tagged InDesign consultation paper, the same template as the Approach Document but with no
running head (only a page number) and a margin marker "1.1" per chapter-scoped
paragraph. Body region: Chapters 1-3, PDF pages 3-14. Not in the region, by
declaration: the contents (p2); Annex 1 (p15, the five questions again: they
are already printed in chapters 2 and 3, and are served there as text), Annexes
2-4 (pp 16-22: cost benefit analysis, compatibility statement, abbreviations,
numbered "1." again under each annex with sub-headings, which the splitter's
restart headings do not allow) and Appendix 1 (pp 23-91, the draft Handbook
instrument, with its own legal numbering and tracked changes).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=14,
    header_patterns=(),
    has_running_head=False,
    # the paper has no footnotes: declared, so a stray footnote-sized number fails the run
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    bold_families=frozenset({"Effra"}),
    # Chapter label (27px) and title (33px) are one level-1 heading; 24px and 21px are sub-headings
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4},
    heading_colours=frozenset({"#701b45", "#945374"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    # "Chapter 2 Proposed changes" opens with its first sub-heading, not a paragraph: serve every chapter title
    title_unit_levels=(1,),
)
