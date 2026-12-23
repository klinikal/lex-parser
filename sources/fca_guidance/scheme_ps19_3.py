"""How PS19/3 (General standards and communication rules for the payment services and e-money sectors, February 2019) prints its structure.

A tagged InDesign policy statement in the PS19/22 template: a three-line running head (a "Search" button, the FCA name and
the title), a page number, chapter-scoped paragraphs "1.1", no footnotes. Body region: Chapters 1-5, PDF pages 3-26
(printed page numbers equal PDF page numbers). Not in the region, by declaration: the cover and contents (pp 1-2), Annex 1
(the respondents, p27), Annex 2 (the abbreviations, pp 28-29) and Appendix 1, the made rules (pp 30-45, the legal instrument).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=26,
    header_patterns=(r"General standards and communication rules for the payment services and e-money sectors",),
    cell_order_pages=(4,),  # the table in 1.6, read cell by cell
    block_starts=True,
    header_band=62.0,  # the head sits lower than the Approach Document's: its title line ends at y 54.7
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (17, False): 3, (18, True): 4, (17, True): 5},
    heading_colours=frozenset({"#701b45", "#eb595e"}),
    # "Our response" is white on a box
    heading_colour_text={"#ffffff": r"Our response:?"},
    heading_exclude=(r"Q\d+:",),
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    not_splits=frozenset({"CP 18/21"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    # three lines that wrap onto a number: a table cell ("BCOBS / 2 on currency transfer services", p4), "Principle / 7
    # (‘clear, fair and not misleading’)" (2.24) and "in Chapter / 2. Relevant industry bodies" (5.x)
    prose_line_starts=("2 on currency transfer services", "7 (‘clear, fair and not", "2. Relevant industry bodies"),
    # the author's own spaced dashes: "CP18/21 - General standards ..." (1.1) and "in the UK - unless ..."
    keep_spaced_dashes=("21 - General", "UK - unless"),
    title_unit_levels=(1,),  # a chapter that opens with a sub-heading ("2 Scope ... / Overview") still serves its title
)
