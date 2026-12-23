"""How the FCA's Dear CEO letter of 5 March 2024 (common control failings in anti-money laundering frameworks) prints its structure.

An eight-page Word letter (untagged), pp 1-3 the letter and pp 4-8 its Appendix A (common control failings). No
numbered paragraphs, no running head, a footer "Page N of 8". Bold lines are headings: the title, "Actions you need to
take" and the appendix title (level 1) and the appendix's numbered "1. Business Model" ... "4. ..." (level 2); the
appendix's underlined sub-headings are regular weight and are declared as literal headings (level 3). The page 1
letterhead (the address block) is an image. The date, the e-mail line, the salutation (p1) and the closing (p3) are
not the letter's text and are declared as decoration.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=8,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Page \d of 8",),
    footer_band=770.0,
    block_starts=True,
    blank_line_blocks=True,
    footnote_first=1,
    footnote_count=0,
    bold_markup=True,
    heading_sizes={(18, False): 1},
    heading_colours=frozenset({"#000000"}),
    heading_exclude=(r"\d\. .*",),
    decoration_pages=(1, 3),
    decoration_patterns=(r"\d{1,2} \w+ \d{4}", r"Email: \S+", r"Dear Chief Executive Officer,", r"Yours faithfully,"),
    decoration_count=4,
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(HeadingRule(2, r"(?P<number>(?P<n>\d))\.\s+(?P<title>[A-Z].*)", lines=1, expected=4, sequential=True),),
    literal_headings={
        "Discrepancies between firms’ registered and actual activities": 3,
        "Lack of Financial Crime controls to keep pace with business growth": 3,
        "Business Wide Risk Assessments (BWRA)": 3,
        "Customer Risk Assessments (CRA)": 3,
        "Lack of resources for Financial Crime": 3,
        "Inadequate training": 3,
        "Absence of a clear audit trail for Financial Crime related decision-making": 3,
    },
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    # a bullet list stays in one unit with its lead-in, the glyphs kept in the text
    prose_line_starts=("• ",),
    # the author's dashes, printed with spaces (the appendix title; "... business address - change, or ..."); each is kept, not joined as a wrapped word
    keep_spaced_dashes=("A - COMMON", "details - such", "address - change"),
    closing_blocks=True,
    title_unit_levels=(1, 2, 3),
)
