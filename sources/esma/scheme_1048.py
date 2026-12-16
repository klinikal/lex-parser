"""How ESMA75-453128700-1048 (Opinion to support the convergent application of MiCA: broker models) prints its structure.

An Opinion, not a guideline: seven pages, no contents page and no tables; the body is the whole
document (pages 1-7), page numbers as printed. The cover has the date and reference above a two-line
title; nine numbered sections ("1 Legal basis" ... "9 Promotion of common supervisory approaches
by ESMA", no dot after the number, some titles wrap to a second line) carry paragraphs 1-42, which
run straight through. Paragraph 13 has points a., b., c.; paragraph 23 has bullets.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document (an Opinion). Nine numbered sections without a dot (two with a wrapped title),
# numbered paragraphs, points "a." "b." "c." and bullets, ten footnotes. Footnote 3 has words set at the
# body's own size, so the poppler script starts the footer at the page's first footnote number instead of
# trusting the size rule alone. Its three kerning splits and two spaced dashes are declared.
LAYOUT = PdfLayout(
    first_page=1,
    last_page=7,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=10,
    furniture_lines=3,  # the date and the reference above the title, and the address line
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "platform s", "setup s", "th e", "a n", "advertise d", "do es", "the se", "flow s", "2 3", "ex ecution",
        # not proposed with confidence by the heuristic; found by the poppler comparison
        "principle s", "incentive s", "third ‐country",
    }),
    not_splits=frozenset({"with EU", "through EU"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>[1-9])\s+(?P<title>[A-Z].*)"),),
    title_lines=(
        "Opinion",
        "Opinion to support the convergent application of MiCA",
    ),
    keep_spaced_dashes=("decision - on", "order - to"),  # the author's own dashes ("the very decision - on an ex-ante basis")
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha", line_start_only=True),
        PointRule("bullet", r"(?P<key>•)", "bullet"),
    ),
)
