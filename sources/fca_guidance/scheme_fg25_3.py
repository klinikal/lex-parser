"""How FG25/3 (The treatment of politically exposed persons for anti-money laundering purposes, 7 July 2025, revised
15 July 2025) prints its structure.

A Word export (tagged, 19 pages) in the FG24/6 template: chapter-scoped paragraphs "1.1" in Chapters 1-2, then the
guidance itself ("Final Guidance", pp 7-19) as unnumbered prose under headings. No running head, no footnotes, a footer
line "Financial Conduct Authority" / "Page N of 19". Body region: PDF pages 1-19 (printed page numbers equal PDF page
numbers). The cover shares page 1 with chapter 1, so it is declared as decoration, by exact line and by count (6 lines).
No contents page and no outline: the top-level sections have no independent list to be compared with.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=19,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 19"),
    block_starts=True,
    # Reviewed against the PDF (1 candidate): "a cross" is two real words ("a cross-border ..."), not one word cut by kerning.
    not_splits=frozenset({"a cross"}),
    footnote_first=1,
    footnote_count=0,
    # the cover block at the top of page 1, line by line: removed and counted
    decoration_patterns=(
        r"Finalised Guidance",
        r"FG 25/3 The treatment of politically",
        r"exposed persons for anti-money",
        r"laundering purposes",
        r"07/07/2025 \(Revised version published 15/07/2025 to add a bullet point to the ‘Who should be",
        r"treated as a PEP’ section on page 12\. This was intended to be included in the original document\.\)",
    ),
    decoration_pages=(1,),
    decoration_count=6,
    bold_markup=True,
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (15, False): 3},
    regular_heading_sizes=frozenset({(21, False), (30, False)}),
    heading_colour_text={"#ffffff": r"Response|Feedback"},
    heading_colours=frozenset({"#6f1b45"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2, 3),
    # the source prints "2.15" twice (the feedback paragraph, then, under "Response", the response to it: pp 4-5) and goes on
    # with 2.16. The repeat cannot be a second numbered paragraph (two units with one number are two ids "p2.15"), so it is
    # declared prose: served, in order, as the text of the "Response" heading's article.
    prose_line_starts=("2.15 We understand the challenges that firms may face",),
    # printed "held - Regulation 35(3A)" (a bullet's lead-in); kept as printed, not joined
    keep_spaced_dashes=("held - Regulation",),
)
