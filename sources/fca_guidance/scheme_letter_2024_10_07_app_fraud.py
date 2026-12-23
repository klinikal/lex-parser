"""How the FCA's Dear CEO letter of 7 October 2024 (APP fraud reimbursement, payment and e-money institutions) prints its structure.

A five-page Word letter, tagged, with no numbered paragraphs, no running head and a page number at the foot. Bold
lines are headings (level 1), italic lines under "Our expectations" are sub-headings (level 2). Footnotes 1-9. The
date, the salutation and the sign-off (pp 1 and 5) are not the letter's text and are declared as decoration.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=5,
    header_patterns=(),
    has_running_head=False,
    block_starts=True,
    footnote_first=1,
    footnote_count=9,
    footnote_zone_y=600.0,
    small_ratio=0.9,
    page_number_band=760.0,
    page_number_x_min=500.0,
    bold_markup=True,
    italic_markup=True,
    blank_line_blocks=True,
    heading_sizes={(18, False): 1, (18, True): 2},
    regular_heading_sizes=frozenset({(18, True)}),
    heading_colours=frozenset({"#000000"}),
    decoration_pages=(1, 5),
    decoration_patterns=(r"\d{1,2} \w+ \d{4}", r"Dear Chief Executive Officer", r"Yours faithfully,", r".*, Director, .*", r"Competition"),
    decoration_count=5,
)

SCHEME = NumberingScheme(
    noun="paragraph",
    # a letter has no numbered headings or paragraphs: the rules below never match, the headings come from type
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    # a bullet list stays in one unit with its lead-in, the glyphs kept in the text
    prose_line_starts=("• ",),
    closing_blocks=True,
    title_unit_levels=(1, 2),
)
