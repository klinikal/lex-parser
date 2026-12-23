"""How the FCA's portfolio letter of 3 February 2025 (FCA priorities for payments portfolio firms) prints its structure.

A six-page Word letter (tagged) with no numbered paragraphs, no running head and no footnotes. A page number is set
right-aligned at the foot of pp 2-6; p1 prints a registered-office line there instead (the footer pattern takes either).
Bold lines are headings (level 1): the title, the three "Outcome" headings, "Governance, oversight and leadership ...",
"Preparing for the future" and "Next steps". The underlined sub-headings are regular weight and are declared as literal
headings (level 2). The date and salutation (p1) and the sign-off (p6) are not the letter's text and are declared as
decoration.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=6,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Registered as a Limited Company.*|\d",),
    footer_band=755.0,
    block_starts=True,
    blank_line_blocks=True,
    # the outcomes (listed without bullets on pp 2 and 6) stay with the line that introduces them
    block_join_after=(r".*outcomes:",),
    footnote_first=1,
    footnote_count=0,
    bold_markup=True,
    heading_sizes={(15, False): 1},
    heading_colours=frozenset({"#000000"}),
    decoration_pages=(1, 6),
    decoration_patterns=(r"\d{1,2} \w+ \d{4}", r"Dear Chief Executive Officer", r"Yours faithfully,",
                         r"[A-Z][a-z]+ [A-Z][a-z]+", r"Director of .*"),
    decoration_count=5,
)

SCHEME = NumberingScheme(
    noun="paragraph",
    # a letter has no numbered headings or paragraphs: the rules below never match
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    literal_headings={
        "Innovation": 2,
        "Consumer Duty": 2,
        "Financial crime": 2,
        "Operational resilience": 2,
        "Safeguarding": 2,
        "Prudential risk": 2,
        "Wind-down planning": 2,
    },
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    # a bullet list stays in one unit with its lead-in, the glyphs kept in the text
    prose_line_starts=("• ",),
    closing_blocks=True,
    title_unit_levels=(1, 2),
)
