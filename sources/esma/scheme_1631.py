"""How ESMA75-113276571-1631 (ESMA Statement on MiCA Transitional Measures (end of transitional periods), 2025-12-04) prints its structure.

A two-page statement with no numbered paragraphs. Vertical gaps separate unnumbered paragraphs.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document (a statement). No numbered paragraphs and no sub-headings: doc_type "statement",
# legal_weight "non_binding", numbered_paragraphs=0, dates inferred from the cover. The printed title is a
# literal heading. The first list uses i. and ii. Later dash and circle bullets open unnumbered blocks
# with their glyphs kept in the text. repeated_footnote_markers=(3,): footnote 3 is
# cited twice in the first paragraph, and the gate counts the extra marker. One dash is declared ("and -
# it"): a dash bullet opens the line after "... under MiCA, and". The poppler comparison ignores a token
# that is only hyphens. No landing page was found by search, so the PDF URL stands in (ASSUMPTION in the
# registry).
LAYOUT = PdfLayout(
    first_page=1,
    last_page=2,
    header_patterns=(),
    positional_footnotes=True,
    block_starts=True,
    blank_line_blocks=True,
    block_markers=("-", "o"),
    footnote_first=1,
    footnote_count=4,
    repeated_footnote_markers=(3,),  # footnote 3 is cited twice in the first paragraph
    furniture_lines=3,
    word_repairs=frozenset({'provide d', 'the ir', 'th e'}),
    not_splits=frozenset(set()),
)

SCHEME = NumberingScheme(
    closing_blocks=True,
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    literal_headings={
        'ESMA Statement on MiCA Transitional Measures': 1,
    },
    emphasised_prose=(  # one entry per printed line
        'considerable caution and assess their compliance with MiCA upholding',
        'which they are clients are authorised to provide crypto asset services under',
    ),
    keep_spaced_dashes=('and - it',),  # a dash bullet ("- it is important ...") opens the line after "... under MiCA, and"
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    points=(
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman", line_start_only=True),
    ),
)
