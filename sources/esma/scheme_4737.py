"""How ESMA65-294529287-4737 (revised guidelines on outsourcing to cloud service providers, 30 September 2025) prints its structure.

Body region: pages 3-18 (page 1 is the cover, page 2 the contents); printed page numbers are the PDF's.
Chapters 1-5 are printed without a dot, sections "2.1" ... "4.2", then "Guideline N. Title" (9) under chapter 5.
Paragraphs 1-48 run straight through; lists are "a)" points with "i." sub-points. Abbreviations in
section 2.2 are read as a two-column table from text positions.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Chapters 1-5 (no dot), sections 2.1-4.2, nine "Guideline N." headings (ids by
# position: the chapter and the guideline share a number), "a)" points with "i." sub-points under 20(a). It
# revises ESMA50-164-4285 and narrows the addressees to the depositaries of AIFs and UCITS that are not
# financial entities under DORA.
#
# Only the abbreviations have one line per row. The references and definitions remain plain lines:
# the PDF's tags cut a row that runs over a page (DORA, "cloud computing") into a second table,
# and the geometry reading cannot take the fragment as a row. Poppler reads those columns in another order, so the committed ordered test
# compares the two table blocks as bags of the same words (the script reports four reading-order differences
# in them and no other). "a) depositaries ..." and "b) depositaries ..." in the "firms" definition are
# declared prose lines (the list restarts after "c)"). The 2.3 heading is set in the regular face at 14pt
# (the PDF lost its bold), so a line set clearly larger than the body (1.1 times) counts as a heading line
# for the typography cross-check.
LAYOUT = PdfLayout(
    first_page=3,
    last_page=18,
    header_patterns=(),
    positional_footnotes=True,
    untagged_tables=("2.2 Abbreviations",),
    table_row_counts=(3,),
    footnote_first=1,
    footnote_count=13,
    furniture_lines=0,
    word_repairs=frozenset({'cont ract', 's ervices', 'noti fications', 'sh ould', 'obligati ons', 'dat a),'}),
    not_splits=frozenset({'cloud s', 'firm sh'}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    tables={"2.2": "abbreviation"},
    headings=(
        HeadingRule(1, r"(?P<number>[1-5])\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d)\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>)(?P<title>Guideline \d+\. .*)"),
    ),
    literal_headings={"Who?": 2, "What?": 2, "When?": 2},
    positional_heading_ids=True,  # "Guideline 3." and chapter 3 share a number
    # the "firms" definition prints its own "a) ... b) ..." list after "critical or important function" ended at "c)"
    prose_line_starts=("a) depositaries referred to", "b) depositaries referred to"),
    emphasised_prose=(  # one entry per printed line
        'cloud services means services provided using cloud computing;',
        'cloud computing or cloud means a paradigm for enabling network access to a',
        'scalable and elastic pool of shareable physical or virtual',
        'resources (for example servers, operating systems,',
        'networks, software, applications, and storage equipment)',
        'cloud service provider means a third -party delivering cloud services under a',
        'cloud outsourcing arrangement;',
        'sub-outsourcing means a situation where the CSP further transfers the',
        'outsourced function (or a part of that function) to another',
        'service provider under an outsourcing arrangement;',
        'cloud deployment model means the way in which cloud may be organised based',
        'on the control and sharing of physical or virtual resources.',
        'Cloud deployment models include community',
        ', hybrid ,',
        'private and public clouds;',
        'firms a) depositaries referred to in Article 21(3)(c) and in Article',
        '21(3), third subparagraph, of AIFMD (‘depositaries of',
        'alternative investment funds (AIFs)’);',
        'b) depositaries referred to in Article 23(2)(c) of UCITS',
        'Directive (“depositaries of UCITS”).',
    ),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_close", r"(?P<key>[a-z])\)", "alpha", line_start_only=True),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman", line_start_only=True),
    ),
)
