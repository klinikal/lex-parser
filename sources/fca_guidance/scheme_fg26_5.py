"""How FG26/5 (Application of the Consumer Duty to Cryptoasset Firms, 30 June 2026) prints its structure.

A Word export (tagged, 21 pages) in the FCA's finalised-guidance dress, the same as FG24/6: chapter-scoped
paragraphs "1.1", no running head, no footnotes, a footer line on every page ("Financial Conduct Authority" and
"Page N of 21"). Body region: Chapters 1-4, PDF pages 1-21 (printed page numbers equal PDF page numbers). The cover
shares page 1 with chapter 1, so it is declared as decoration, by exact line and by count (5 lines).
Not in the region, by declaration: that cover block (the document type, title, reference and date).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=21,
    header_patterns=(),
    has_running_head=False,
    # the footer: two lines on every page, each matched once per page (the gate also reads the number)
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 21"),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    # the cover block at the top of page 1, line by line: the five lines, removed and counted
    decoration_patterns=(
        r"Finalised Guidance",
        r"Application of the Consumer Duty to",
        r"Cryptoasset Firms",
        r"FG26/5",
        r"Published: 30 June 2026",
    ),
    decoration_pages=(1,),
    decoration_count=5,
    # Word subsets the bold face under the regular face's family name, so bold is read from its <b> markup
    bold_markup=True,
    # chapter number at 42 and title at 30; section titles at 21; sub-sections at 18; the 17px "Duty Rules and
    # Guidance" / "Cryptoasset Guidance" labels that head each part of a chapter
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (17, False): 4},
    regular_heading_sizes=frozenset({(21, False), (18, False), (17, False)}),
    heading_colours=frozenset({"#6f1b45"}),
    # Reviewed against the PDF (2 candidates): each is two real words ("Part 4A" a reference, "a broad"), not one
    # word cut by kerning.
    not_splits=frozenset({"Part 4A", "a broad"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    # "CRYPTO 6 - 8" is a range; the staking example uses a spaced hyphen as a dash ("a staking service - such as fees ... during staking - occurring
    # after ..."), not a wrapped word
    keep_spaced_dashes=("6 - 8", "service - such", "staking - occurring"),
    closing_blocks=True,
    title_unit_levels=(1, 2, 3, 4),
)
