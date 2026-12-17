"""How ESMA35-1872330276-2030 (reverse solicitation under MiCA) prints its structure.

Body region: pages 3-16 (page 1 is the cover, page 2 the contents). The printed page number
is the PDF page minus 2: the body is numbered from 1. Paragraphs 1-40 run straight through;
chapters 1-6 ("6 Guidelines ..." has no dot), sections "5.1" ... "6.3" whose titles end
"(Guideline N)", and an Annex whose table lists examples by guideline.

Bullets are "●" in paragraph 12 and "•" in paragraph 32. The Annex table is "Guideline |
Description": its tree merges several examples into one row, so rows come from text
positions (`tables="geometry"`); the column-heading row is declared and dropped.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

ANNEX = (
    "Annex – Non-exhaustive list of examples of circumstances\n"
    "where a third-country firm is likely to be regarded as\n"
    "soliciting clients in the Union"
)
ANNEX_TITLE = " ".join(ANNEX.split("\n"))

LAYOUT = PdfLayout(
    first_page=3,
    last_page=16,
    header_patterns=(),
    positional_footnotes=True,
    page_number_offset=-2,
    footnote_first=1,
    footnote_count=6,
    tables="geometry",
    table_row_counts=(2, 3, 1, 1, 14),  # 2.1, 2.2, 2.3, then the Annex: 1 row on p14, 14 on p15-16 (two tree tables)
    furniture_lines=0,
    table_headers=("Guideline | Description",),
    table_header_row_count=1,
    # a second paragraph of an example's description sits in the second column alone
    empty_first_column_continues=True,
    table_continuation_blocks=7,  # Annex row 1: two paragraphs and i)-iv). Row 12: one further paragraph.
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "th ird-country", "s ervices", "s olicitation", "sh ould", "Gi ven", "ge neric", "indi cation",
        "a pplication", "rec eives", "tak e",
        # not proposed by the heuristic; found by the poppler comparison
        "form s", "cr ypto-assets", "unauthor ised",
    }),
    not_splits=frozenset({"firm sh", "with EU", "target EU"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-6])\.?\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d)\s+(?P<title>[A-Z].*)"),
    ),
    literal_headings={
        "Who?": 2, "What?": 2, "When?": 2,
        # three lines, then the unnumbered lead-in sentence: a numbered rule would read that as the title
        ANNEX: 1,
    },
    keep_spaced_dashes=("not - to",),  # "regulated or not - to display": the author's own dash
    wrapped_hyphen_rules=True,  # "regional - or country-specific", "non- EU"
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(PointRule("bullet", r"(?P<key>[●•])", "bullet"),
            PointRule("roman_paren", r"(?P<key>[ivx]+)\)", "roman", line_start_only=True)),
    tables={"2.1": "reference", "2.2": "abbreviation", "2.3": "definition", ANNEX_TITLE: "annex_examples"},
)
