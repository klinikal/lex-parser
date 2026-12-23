"""How FG20/1 (Our framework: assessing adequate financial resources, June 2020) prints its structure.

An untagged Word print-out (35 pages) with NO numbered paragraphs: a running head ("Finalised guidance"), a footer
("Financial Conduct Authority" and "Page N of 35"), and headings told apart by size and colour only. Body region: the
Foreword, the Introduction and Chapters 1-3, PDF pages 2-27 (printed page numbers equal PDF page numbers). Chapter 3's
three subject areas are headed "1. Financial resources" and so on. Not in the region, by declaration: the cover and
contents (p1) and Annexes 1-4 (pp 28-35: the feedback statement and cost benefit analysis, the list of respondents,
the legal statements and the abbreviations).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=2,
    last_page=27,
    header_patterns=(r"Finalised guidance",),
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 35"),
    block_starts=True,
    blank_line_blocks=True,
    bullet_glyphs=("\uf0b7",),
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(24, False): 1, (21, False): 1, (21, False, "#d6828a"): 2, (21, False, "#d5838b"): 2, (17, False): 3,
                   (15, False): 4},  # the bold sub-headings at the text's own size ("Stressed circumstances")
    bold_families=frozenset({"F4"}),
    bold_markup=True,  # the headings here are set in the regular weight (declared below); the markup read is the declared opt-in
    regular_heading_sizes=frozenset({(24, False), (21, False), (17, False)}),
    # the lead paragraph of Chapter 1 is set in the heading's size and colour but is running text (4 lines)
    heading_exclude=(r"Our supervision work aims to avoid disorderly failure and minimise harm to consumers and", r"to the integrity of the UK financial system\. The inability of a firm to compensate", r"consumers, and the transfer of these costs to other markets participants via the FSCS levy,", r"is unfair and places an unnecessary burden on other firms\."),
    heading_colours=frozenset({"#701b45", "#000000", "#d6828a", "#d5838b"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    # the document numbers no paragraph: a pattern that can never match
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2),
)
