"""How PS26/18 (Cryptoasset Perimeter Guidance, September 2026) prints its structure.

A tagged InDesign policy statement in the PS26/9 template (colours differ): no running head, a page number at the foot,
chapter-scoped paragraphs "1.1". Body region: Chapters 1-7, PDF pages 4-31 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of non-confidential
respondents (pp 32-33); Annex 2, the cost benefit analysis (p34); Annex 3, the compatibility statement (p35); Annex 4,
the abbreviations (pp 36-37); and Appendix 1, the made rules (pp 38-140, the legal instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=31,
    header_patterns=(),
    has_running_head=False,
    # p6: in block order the 1.19 lead-in ("This may include:") is read after the bullets that follow it; y order puts it
    # back (found by the reading-order check against poppler)
    y_order_pages=(6,),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our response"},
    heading_exclude=(r"Question \d+(\.\d+)?:",),
    heading_colours=frozenset({"#691547", "#8d5575"}),
    # Reviewed against the PDF (3 candidates): each is two real words, a word and "UK" or a reference ("Part 4A"), not
    # one word cut by kerning.
    not_splits=frozenset({"Part 4A", "sufficient UK", "with UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 3, 4, 5),
)
