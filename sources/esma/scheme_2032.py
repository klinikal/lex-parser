"""How ESMA35-1872330276-2032 (transfer services for crypto-assets under MiCA) prints its structure.

Body region: pages 4-10 (page 1 is the cover, 2 and 3 the contents). Printed page numbers are
the PDF's. Chapters 1-5 are printed without a dot, sections "5.1" ... "5.5" end "(Guideline N)",
bullets are "•", and paragraph 1 has "(i)/(ii)" points. Rows come from text positions refined by
the tree (`tables="geometry"`): the abbreviations are set line after line.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Paragraph 4 goes on after a blank line ("These guidelines apply without prejudice
# to the relevant rules under PSD 2 ..."). The layout opts in (block_starts, blank_line_blocks,
# closing_blocks), so that sentence is its own unnumbered paragraph, "section 3 (unnumbered paragraph 1)",
# and paragraph 4 ends at its own block.
LAYOUT = PdfLayout(
    block_starts=True,  # paragraph 4 goes on in a second block after a blank line: one unit per block
    blank_line_blocks=True,
    # poppler reads this printed heading out of order ("5.2 Information on (Guideline 2) 17. individual ...")
    poppler_bagged_headings=("5.2 Information on individual transfers for crypto-assets (Guideline 2)",),
    first_page=4,
    last_page=10,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=5,
    tables="geometry",
    rows_split_by_tree=True,  # the abbreviations are set line after line: the tree's rows mark the boundaries
    empty_first_column_continues=True,  # an abbreviation's second line sits in the description column alone
    table_row_counts=(3, 4),  # 2.1 (TOFR runs over a page), 2.2
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "Parlia ment", "a uthority", "t he", "1 9", "t ransfer", "clien ts", "provisio n", "o f", "relati onship",
        # not proposed by the heuristic; found by the poppler comparison
        "an d/or", "comp ly,", "clien t’s", "c rypto-asset",
    }),
    not_splits=frozenset({"n o", "a t"}),
)

SCHEME = NumberingScheme(
    closing_blocks=True,
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\.?\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d+)\s*(?P<title>[A-Z].*)"),
    ),
    literal_headings={"Who?": 2, "What?": 2, "When?": 2},
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("roman_paren", r"\((?P<key>[ivx]+)\)", "roman", line_start_only=True),
        PointRule("bullet", r"(?P<key>[●•])", "bullet"),
    ),
    tables={"2.1": "reference", "2.2": "abbreviation"},
)
