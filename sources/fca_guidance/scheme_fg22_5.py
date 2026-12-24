"""How FG22/5 (Final non-Handbook Guidance for firms on the Consumer Duty, July 2022) prints its structure.

A tagged InDesign finalised guidance in the Approach Document template: a two-line running head, a page number, chapter-scoped
paragraphs "1.1", no footnotes. Body region: Chapters 1-11, PDF pages 3-120 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-2) and the back cover (p121).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=120,
    # the two-column and three-column tables (action tables, methodologies), read cell by cell so a wrapped cell keeps its sentence
    cell_order_pages=(54, 55, 69, 70, 85, 86, 91, 108, 109,),
    cell_order_stop={86: 465.0},  # the "Example - good practice" panel under the table on p86 (it starts at y 470) is not a cell
    header_patterns=(r"FG22/5 Final non-Handbook Guidance for firms on the Consumer Duty",),
    block_starts=True,
    header_band=62.0,  # the head sits lower than the Approach Document's: its title line ends at y 54.7
    # pages where poppler's block order attaches a side-by-side box or marginal block to the wrong paragraph
    y_order_pages=(3, 26, 34, 36, 37, 48, 49, 50),
    # the publisher's boilerplate under the last paragraph of p120 (a five-line box): removed by exact line, counted
    decoration_patterns=(
        r"All our publications are available to download from www\.fca\.org\.uk\. If you would like",
        r"to receive this paper in an alternative format, please call 020 7066 7948 or email:",
        r"publications_graphics@fca\.org\.uk or write to: Editorial and Digital team, Financial",
        r"Conduct Authority, 12 Endeavour Square, London, E20 1JN",
        r"Sign up for our news and publications alerts",
    ),
    decoration_pages=(120,),
    decoration_count=5,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (17, False): 4, (18, True): 4},
    heading_colours=frozenset({"#701b45"}),
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    not_splits=frozenset({"life cycle", "data/ monitoring", "collect MI", "log on", "review MI", "feed back"}),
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
    title_unit_levels=(1,),  # a chapter that opens with a sub-heading ("2 Scope ... / Overview") still serves its title
)
