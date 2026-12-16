"""How ESMA35-24871704-2922 (knowledge and competence under MiCA) prints its structure.

Body region: pages 4-19 (the contents are pages 2-3). Printed page numbers are the PDF's.
Paragraphs 1-41 run straight through, including through the Annex, whose illustrative
examples are numbered on from 29 under unnumbered sub-headings. Chapters 1-5 have no dot,
sections "5.1" ... "5.4" end "(Guideline N)". The definitions are lettered points ("a." ...
"g.") of paragraph 4, not a table. Bullets are "●".

The PDF has NO table tags: sections 2.1 and 2.2 are two-column tables read from the text
positions under their printed headings (`untagged_tables`).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. A PDF with no table tags at all, so it uses untagged_tables: each declared heading
# ("2.1 Legislative references") opens a two-column table read from text positions (the second column's left
# edge splits the cells; each line that starts in the first column starts a row). A wrapped first-column
# line would be read as a new row, so this suits glossary-style tables only; table_row_counts is what checks
# it.
#
# Closing blocks: opted in (block_starts, closing_blocks). There are six blocks (two after point (j) of
# paragraph 18, two each after paragraphs 21 and 26): text that starts back at the paragraph's own indent
# after a list would otherwise be glued to the last point. Each is its own unnumbered paragraph (id
# <article>.u<k>). The merge is tested in test_esma_2922.py.
LAYOUT = PdfLayout(
    block_starts=True,  # closing paragraphs after a list of points start back at the paragraph indent
    moved_number_runs=True,  # poppler prints paragraph numbers 19 and 20 together, ahead of 19's long bullet list
    # footnote 4 is set on a 16pt heading at 10.5pt: the raised-and-smaller rule reads it, for this number only
    heading_footnote_markers=(4,),
    # poppler prints paragraph 20's number 182 words before it, ahead of paragraph 19's long bullet list
    moved_number_window=200,
    first_page=4,
    last_page=19,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=13,
    tables="geometry",
    rows_split_by_tree=True,
    table_row_counts=(4, 3),  # 2.1, 2.2: found by their printed headings, no tags
    untagged_tables=("2.1 Legislative references", "2.2 Abbreviations"),
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "an d", "tak e", "resp ect", "giv ing", "knowledg e", "de scription", "min imum", "sh ould", "produ cts",
        "contain s", "service s",
        # not proposed by the heuristic; found by the poppler comparison
        "ex cept",
    }),
    not_splits=frozenset(),
)

SCHEME = NumberingScheme(
    closing_blocks=True,  # ... and go to the paragraph's trailing_text, not to the last point
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\.?\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d+)\s*(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        "Annex: Illustrative examples of the application of certain\naspects of the guidelines": 1,
        "Examples relating to the scope of the guidelines": 2,
        "General examples relating to Guideline 1:": 2,
        "Examples relating to the Guidelines 1, 2 and 3:": 2,
        "Examples relating to Guidelines 3 and 4": 2,
        "Examples relating to Guideline 4": 2,
    },
    # a cross-reference wrapped so that its number opens a line: "...set out in paragraph" / "18. This should..."
    prose_line_starts=("18. This should be demonstrated",),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha", line_start_only=True),
        PointRule("bullet", r"(?P<key>[●•])", "bullet"),
    ),
    tables={"2.1": "reference", "2.2": "abbreviation"},
)
