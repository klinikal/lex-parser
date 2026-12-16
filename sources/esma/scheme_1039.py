"""How ESMA75-453128700-1039 (supervisory practices against market abuse under MiCA) prints its structure.

Body region: pages 3-14 (the cover is page 1, the contents page 2). The printed page number is the
PDF page minus 1. This document's numbering is its own:

  * chapters are "1." ... "4." but the compliance chapter has NO number ("Compliance and
    reporting obligations", sections "3.1." and "3.2." that belong to it by their numbers);
  * sections end in a dot ("4.1.") and wrap their "(Guideline N)" onto a second line;
  * paragraphs are numbered only in chapter 4 (1 ... N); chapters 1-3 are unnumbered text, and
    the scope sub-headings carry their margin numbers ("1 Who?");
  * footnote references are plain digits in the body's own type ("MEV 5 strategies"), not
    superscripts (`inline_footnote_markers`);
  * tables are tagged by column: rows from text positions (`tables="geometry"`).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. inline_footnote_markers: footnote references are set as plain digits in the body's
# own type ("MEV 5 strategies"), not superscripts. A footer number with no small body-side partner takes the
# one operand on the page that is exactly that number in the middle of a line; a number that opens a line is
# a paragraph number and is never taken; none or several still fail. Headings are set in bold or italic and
# wrap only onto lines that are bold or italic, so unnumbered text under a heading (chapters 1-3) is not
# swallowed into its title.
#
# Block detector: opted in (block_starts, blank_line_blocks, closing_blocks). Chapters 3, 3.1 and 3.2 hold
# 2, 2 and 3 paragraphs each; with blank_line_blocks each is its own unnumbered paragraph (otherwise one
# unit per chapter). Ten block starts are recorded, of which seven split a passage; the others open a
# passage and need no split. The lettered lists in seven paragraphs (20, 25, 27, 35, 37, 38, 39) are points
# (alpha_paren).
LAYOUT = PdfLayout(
    block_starts=True,  # chapters 1-3 hold several paragraphs each: one unit per source block
    blank_line_blocks=True,
    # footnote 5 stands on a heading: the comparison may read it as a lone number after the heading's last word
    heading_footnote_markers=(5,),
    # poppler reads this printed heading out of order
    poppler_bagged_headings=("4.7. Initiatives to promote market integrity among market participants (Guideline 7)",),
    first_page=3,
    last_page=14,
    header_patterns=(),
    positional_footnotes=True,
    page_number_offset=-1,
    footnote_first=1,
    footnote_count=5,
    tables="geometry",
    table_row_counts=(3, 6, 2),  # 2.1, 2.2, 2.3
    inline_footnote_markers=True,
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "g uidelines", "prevent ion", "detect ion",
        # not proposed by the heuristic; found by the poppler comparison
        "ab use,", "mine rs,", "g uidelines,",
    }),
    not_splits=frozenset(),
)

SCHEME = NumberingScheme(
    closing_blocks=True,  # each block of an unnumbered passage is its own unit
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d+)\.\s*(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "1 Who?": 2,
        "2 What?": 2,
        "3 When?": 2,
        "Compliance and reporting obligations": 1,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition"},
)
