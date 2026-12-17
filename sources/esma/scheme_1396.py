"""How ESMA75-453128700-1396 (ESMA Statement on MiCA Transitional Measures, 2024-12-17) prints its structure.

A two-page statement with no numbered paragraphs. Vertical gaps separate unnumbered paragraphs.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document (a statement). No numbered paragraphs and no sub-headings: doc_type "statement",
# legal_weight "non_binding", numbered_paragraphs=0, dates inferred from the cover. The printed title is a
# literal heading. The five paragraphs below it are separated by gaps.
LAYOUT = PdfLayout(
    first_page=1,
    last_page=2,
    header_patterns=(),
    positional_footnotes=True,
    block_starts=True,
    blank_line_blocks=True,
    footnote_first=1,
    footnote_count=2,
    furniture_lines=3,
    word_repairs=frozenset({'inv estor', 'soone r.”', '6 -month', 'transi tional'}),
    not_splits=frozenset({'State B'}),
)

SCHEME = NumberingScheme(
    closing_blocks=True,
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    literal_headings={
        'ESMA Statement on MiCA Transitional Measures': 1,
    },
    emphasised_prose=(  # one entry per printed line
        'service providers that provided their services in accordance with applicable law before 30',
        'December 2024, may continue to do so until 1 July 2026 or until they are granted or refused',
    ),
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    points=(
        PointRule("bullet", r"(?P<key>[●•])", "bullet"),
    ),
)
