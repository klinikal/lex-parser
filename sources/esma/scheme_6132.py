"""How ESMA75-223375936-6132 (systems and security access protocols under MiCA) prints its structure.

Body region: pages 3-10 (cover page 1, contents page 2). The printed page number is the PDF page
minus 1. Chapters 1-5 have no dot; sections "5.1" ... "5.5" start "Guideline N:"; two unnumbered
sub-headings sit under 5.2. Tables are tagged by column: rows from text positions
(`tables="geometry"`), counts declared.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. A Word export can write a table after the text below it: the definitions table
# follows "3 Purpose" in the content stream. Where a row sits among the body lines of a page is therefore
# read from its position, not from the order of the operands.
LAYOUT = PdfLayout(
    first_page=3,
    last_page=10,
    header_patterns=(),
    positional_footnotes=True,
    page_number_offset=-1,
    footnote_first=1,
    footnote_count=5,
    tables="geometry",
    table_row_counts=(4, 5, 5),  # 2.1, 2.2, 2.3
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "202 2", "pr otocols", "Th e", "s taff", "an d", "informa tion", "th at", "th ose", "o fferor",
        # not proposed by the heuristic; found by the poppler comparison
        "‘o fferors", "Ba nking", "incorporat e", "identif y,",
    }),
    not_splits=frozenset(),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\.?\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d+)\s*(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "Administrative arrangements": 3,
        "Roles and responsibilities": 3,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3),
    title_unit_h_levels=(1, 2, 3),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman", line_start_only=True),),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition"},
)
