"""How ESMA35-43-3172 (MiFID II suitability guidelines, 3 April 2023) prints its structure.

Body region: pages 3-33 (page 1 is the cover, page 2 the contents); the printed page number is the PDF's
minus one. Chapters "I." ... "V." (roman, dotted), sections "I.I" ... "I.IV" in capitals (the first wraps
onto a second line), unnumbered topic headings, then "General guideline N" (12) and "Supporting guidelines"
(12 times) as headings of their own. Paragraphs 1-112 run straight through. "Relevant legislation: ..."
lines are set in the heading face but are prose: declared one entry per printed line.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Roman chapters ("I." to "V."), sections "I.I" to "I.IV" in capitals, twelve
# "General guideline N" and twelve "Supporting guidelines" headings (ids by position, since they repeat),
# two four-row gapless tables. "III." and "Purpose" are read apart by poppler with the last definitions row
# between them: the one declared bag heading (searched in a wider window, 60 words). Paragraph numbers 18,
# 38 and 99 sit up to 159 words from where poppler prints them (moved_number_window=170).
#
# Lists: both bracketed "(a)" lists (paragraphs 53, 66, 108, 109) and "a." lists (paragraph 1) are declared,
# and prose_line_starts covers the wrapped cross-reference "(c) of Article 2(7)".
#
# Block detector: opted in (block_starts, blank_line_blocks, closing_blocks) because five units would
# otherwise hold two source blocks (point 4 of paragraphs 26 and 27 continue in a block after a blank line;
# so do paragraphs 84, 87 and 89). Each continuation is its own unnumbered paragraph. Labels carry "after
# paragraph N" because "Supporting guidelines" is set under every guideline.
LAYOUT = PdfLayout(
    block_starts=True,  # a paragraph or point that continues in a second block after a blank line: one unit per block
    blank_line_blocks=True,
    # poppler reads "III." and "Purpose" apart, with the last row of the definitions table between them
    poppler_bagged_headings=("III. Purpose",),
    # poppler prints paragraph numbers 18, 38 and 99 up to 159 words from where they sit (beside bullet lists)
    moved_number_window=170,
    first_page=3,
    last_page=33,
    header_patterns=(),
    positional_footnotes=True,
    page_number_offset=-1,
    footnote_first=1,
    footnote_count=37,
    tables="tagged",
    table_rows_gapless=(0, 1),  # the two tables: rows set with no space between them
    table_row_counts=(4, 4),
    furniture_lines=0,
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({'int erest.', 'distinction s', 'ins tructions', 'cli ent’s', 'c lient’s', 'pr e-filled', '(s uch', 'curren cy', 'issuer s', 'rega rds', 'str uctured', 'subseque nt', 'guidel ines', 's hould', 'cli ent', 'wa y', 'term s', 'consisten t', 'degr ee', 'th e', 'w hether', 'informat ion', 'take n', 'collec t', 'fir m', 'f inancial', 'noti ons', 'inf ormation', 'par agraph', 'A nother', 'as sessment', 'f irm', 't he', 'requi re', 'asset s', 'f or', 'Ar ticle', 'inv olved', 'c onducted', 'o f', 't heir', 'Artic le', 'cons idered', 'docum entation', 'mark et', 'switc h', 's trategies', 'ensur e', 'incl uding', 'rec ord', 'tha n'}),
    not_splits=frozenset({'as set', 'adopt ad', 'inform ex', 'affect t', 'portfolio s'}),
)

SCHEME = NumberingScheme(
    closing_blocks=True,
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[IV]+)\.\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>I\.[IV]+)\s+(?P<title>[A-Z].*)"),
        HeadingRule(4, r"(?P<title>General guideline (?P<number>\d+))"),
    ),
    literal_headings={
        'Who?': 2,
        'What?': 2,
        'When?': 2,
        'Legislative references': 2,
        'Definitions': 2,
        'Status of the guidelines': 2,
        'Reporting requirements': 2,
        'Arrangements necessary to understand clients': 3,
        'Extent of information to be collected from clients (proportionality)': 3,
        'Reliability of client information': 3,
        'Updating client information': 3,
        'Client information for legal entities or groups': 3,
        'Arrangements necessary to understand investment products': 3,
        'Arrangements necessary to ensure the suitability of an investment': 3,
        'Costs and complexity of equivalent products': 3,
        'Costs and benefits of switching investments': 3,
        'Qualifications of firm staff': 3,
        'Record-keeping': 3,
        'Situations where a representative is foreseen under applicable national law': 5,
        'Situations where no representative is foreseen under applicable national law': 5,
        'Inviting the group of two or more natural persons to designate a representative': 5,
        'Collecting information about each individual client and assessing the suitability for each\nindividual client': 5,
        "Supporting guidelines": 5,
    },
    emphasised_prose=(  # one entry per printed line
        'Relevant legislation: Article 24(1), 24(4) and 24(5) of MiFID II and Article 54(1), of the',
        'Relevant legislation: Articles 16(2) and 25(2) of MiFID II, and Articles 54(2) to 54(5) and',
        'Relevant legislation: Article 25(2) of MiFID II, and Articles 54(2) to 54(5) and Article 55 of',
        'Relevant legislation: Article 25(2) of MiFID II, and Articles 54(7), first subparagraph of',
        'Relevant legislation: Article 25(2) of MiFID II, subparagraph 2 of Article 54(7), and',
        'Relevant legislation: Article 25(2)of MiFID II and Article 54(6) of the MiFID II Delegated',
        'Relevant legislation: Articles 16(2) and 25(2) of MiFID II, and Article 54(9) of the MiFID II',
        'Delegated Regulation.',
        'Relevant legislation: Article 16(2) and 25(2) of MiFID II and Article 21 of the MiFID II',
        'Relevant legislation: Article 25(2) of MiFID II and Article 54(9) of the MiFID II Delegated',
        'Relevant legislation: Articles 16(2) and 25(2) of MiFID II and Article 54(11) and (12) of',
        'the MiFID II Delegated Regulation.',
        'Relevant legislation: Articles 16(2), 25(1) and 25(9) of MiFID II and Article 21(1)(d) of',
        'Relevant legislation: Articles 16(6), 25(5) and 25(6) of MiFID II, and Articles 72, 73, 74',
    ),
    keep_spaced_dashes=('assess - in', 'clients - part', 'group - should', 'guidelines - the', 'purposes - for', 'updated - for',),  # the author's own dashes, as printed
    positional_heading_ids=True,
    title_lines=("Guidelines",),
    # "points (a) to (c) of Article 2(7)" wraps so that "(c) of Article 2(7)" opens a line, twice
    prose_line_starts=("(c) of Article 2(7)",),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4, 5),
    title_unit_h_levels=(1, 2, 3, 4, 5),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha", line_start_only=True),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha", line_start_only=True),
        PointRule("bullet", r"(?P<key>•)", "bullet"),
    ),
    tables={"Legislative references": "reference", "Definitions": "definition"},
)
