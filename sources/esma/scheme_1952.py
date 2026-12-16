"""How ESMA35-36-1952 (MiFID II compliance function guidelines, 6 April 2021) prints its structure.

Body region: pages 3-23 (page 1 is the cover, page 2 the contents); the printed page number is the PDF's.
The correlation table to the 2012 guidelines (chapter "VI.", pages 24-25) is a cross-reference and is not
served: the region ends with paragraph 92. Chapters "I." ... "IV.", three numbered sub-chapters under IV,
a topic heading per guideline ("Guideline on ...") with the legislation it rests on in brackets, then
"Guideline N" (12). Paragraphs 1-92 run straight through; lists are "(a)" points.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Chapters "I." to "IV.", three numbered sub-chapters under IV, a topic heading per
# guideline ("Guideline on ...") with the legislation it rests on in brackets (declared prose, one entry per
# line), then "Guideline N". Chapter IV's title wraps ("... the MiFID II compliance" / "function
# requirements"): the second line is part of the title, and the gate refuses a declared prose line in lower
# case right under a heading as its wrapped continuation.
#
# The correlation table to the 2012 guidelines (chapter "VI.", pages 24-25) is a cross-reference and the
# region ends before it (last_page=23). Lists come in three shapes ("(i)", "(a)" and "a)", one rule each;
# the poppler script serves a point's brackets by the rule that read it, not by the scheme), with bullets
# nested under paragraph 28(a)-(e). Footnote 12 is an ordinary-size digit in the middle of a line
# (inline_footnote_markers). The table is four tables over two pages with a definition row that runs over
# the page (empty_first_column_continues, counts (6, 4, 1, 1)).
#
# Block detector: opted in (block_starts, blank_line_blocks, closing_blocks) for one real finding: paragraph
# 29(c) closes with "with the aim to assess ..." after its three bullets, and that closing text is its own
# unit. Two settings make the detector read this document correctly: marker_hang=12 (the "(a)" items hang
# 18pt, not 28, and a lower default would read a wrapped cross-reference such as "18. This should ..." as a
# list item), and the paragraph indent is read per page where a page sets its own numbered paragraphs (the
# "Who?" page sits further in).
#
# Declared: three spaced dashes of the author's ("monitor - where", "appropriate - whether", "part - for"),
# one compound whose hyphen ends a line ("MiFID-" / "compliance": wrapped_compounds, served "MiFID-
# compliance", counted across the line break by the gate) and moved_number_window=120 (paragraph number 29
# sits 107 words from where poppler prints it).
LAYOUT = PdfLayout(
    block_starts=True,  # paragraph 29(c) closes with text after its bullets, back at the paragraph indent
    blank_line_blocks=True,
    marker_hang=12.0,  # the "(a)" items hang 18pt from their marker, not the usual 28
    # poppler prints paragraph number 29 107 words from where it sits (after a long bullet list)
    moved_number_window=120,
    first_page=3,
    last_page=23,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=12,
    inline_footnote_markers=True,  # a marker set as an ordinary-size digit in the middle of a line
    tables="geometry",
    empty_first_column_continues=True,  # the "firms" definition runs over the page
    table_row_counts=(6, 4, 1, 1),
    furniture_lines=21,
    word_repairs=frozenset({'perfo rmed', 'complianc e', 'complianc e-function', 't he', 'req uires', 'f irm', 'Art icle', 'standard s.', 'r elation', 'b ut', 'Article s', 'compli ance', 's ignificantly', 're views', 'co mpliance', 'cu ts', 'Fir ms', 's taff', 'an y', 'contro l', 'se rvices', 'previ ously', 'the m+eaning', 'staf f', 'the m', 'complia nce', 'with in', 'sh ould', 'activ ities', 'i nvestment', 'offic er', 't hrough', 'demonstra te', 'Co uncil', 'fo llowing', 'dut ies.', 'strengt hen', 'co ntext,', 'inv estment', 'Se nior', 'no t', 'Tr aining', 'ar e', 'coordi nation', 'complian ce', 'o f', '(incl uding', 'proportionat e', 'na tional', 'complai nts.', 'th e', 'fu nctions'}),
    not_splits=frozenset({'function sh', 'specific fu', 'example t', 'significant cu'}),
)

SCHEME = NumberingScheme(
    closing_blocks=True,
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[IV]+)\.\s+(?P<title>[A-Z].*)"),
        HeadingRule(4, r"(?P<title>Guideline (?P<number>\d+))"),
    ),
    literal_headings={
        "Legislative references": 2,
        "Abbreviations": 2,
        "Definitions": 2,
        "Status of the guidelines": 2,
        "Reporting requirements": 2,
        "Who?": 2,
        "What?": 2,
        "When?": 2,
        'Legislative references, abbreviations and definitions': 1,
        '1. Responsibilities of the compliance function': 2,
        '2. Guidelines on the organisational requirements of the compliance function': 2,
        '3. Competent authority review of the compliance function': 2,
        'Guideline on the compliance risk assessment': 3,
        'Guideline on the monitoring obligations of the compliance function': 3,
        'Guideline on the reporting obligations of the compliance function': 3,
        'Guideline on the advisory and assistance obligations of the compliance function': 3,
        'Guideline on the effectiveness of the compliance function': 3,
        'Guideline on the skills, knowledge, expertise and authority of the compliance function': 3,
        'Guideline on the permanence of the compliance function': 3,
        'Guideline on the Independence of the compliance function': 3,
        'Guideline regarding the proportionality with regard to the effectiveness of the\ncompliance function': 3,
        'Guidelines on combining the compliance function with other internal control functions': 3,
        'Guidelines on outsourcing of the compliance function': 3,
        'Guidelines on the review of the compliance function by competent authorities': 3,
    },
    emphasised_prose=(  # one entry per printed line
        '(paragraph 1 and second subparagraph of paragraph (2) of Article 22 of the MiFID II Delegated',
        'Regulation)',
        '(Point (a) and second subparagraph of paragraph (2) of Article 22 of the MiFID II Delegated',
        'Regulation)',
        '(Article 16(2) of MiFID II, paragraphs (1)(e), (2)(c) and (3)(b) of Article 21, paragraphs (2) and',
        '(3) of Article 25 and paragraphs (3) and (7) of Article 26 of the MiFID II Delegated Regulation,',
        'paragraphs (6) and (7) of Article 9 and paragraphs (6) and (8) of Article 10 of the MiFID II',
        'Delegated Directive)',
        '(Articles 22(2)(b) and 27(3) of the MiFID II Delegated Regulation)',
        '(Articles 21(1)(d) and 22(3)(a) of the MiFID II Delegated Regulation)',
        '(Articles 21(1)(d) and paragraphs (a) and (b) of 22(3) of the MiFID II Delegated Regulation)',
        '(first subparagraph of Article 22(2) of the MiFID II Delegated Regulation)',
        '(points (b), (d) and (e) of Article 22(3) of the MiFID II Delegated Regulation)',
        '(Article 22(4) of the MiFID II Delegated Regulation)',
        '(Article 22(3)(d) of the MiFID II Delegated Regulation)',
        '(Articles 22 and 31 of the MiFID II Delegated Regulation)',
        '(Article 7 of MiFID II and Article 22 of the MiFID II Delegated Regulation)',
    ),
    # "... in accordance with Article\n24." wraps so that the number alone opens a line
    prose_line_starts=("24.",),
    keep_spaced_dashes=('monitor - where', 'appropriate - whether', 'part - for'),  # the author's own dashes, as printed
    wrapped_compounds=('MiFID - compliance',),  # "MiFID-" at a line end: served "MiFID-compliance"
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha", line_start_only=True),
        PointRule("roman_paren", r"\((?P<key>[ivx]+)\)", "roman", line_start_only=True),
        PointRule("alpha_close", r"(?P<key>[a-z])\)", "alpha", line_start_only=True),
        PointRule("bullet", r"(?P<key>•)", "bullet"),
    ),
    tables={"Legislative references": "reference", "Abbreviations": "abbreviation", "Definitions": "definition"},
)
