"""How EBA/GL/2022/15 prints its structure — the declarations only.

Body region: the Guidelines proper, pages 9-23 of the Final Report (the
cover page and the Accompanying documents / cost-benefit annex that follow
are excluded: they are the EBA's commentary on the guidelines, not the
guidelines). Everything here is a declaration read by common/narrative_pdf.py
and common/narrative.py; there is no EBA-specific parsing code.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

LAYOUT = PdfLayout(
    first_page=9,
    last_page=23,
    header_patterns=(r"FINAL REPORT AND GUIDELINES ON THE USE OF REMOTE CUSTOMER ONBOARDING SOLUTIONS",),
    footnote_first=9,
    # Reviewed against the PDF (and poppler's extraction): each is a kerning
    # split of one word. Anything else the heuristic proposes fails the run.
    word_repairs=frozenset({
        "staf f", "r emote", "intern al", "inf ormation", "a ccount", "regardi ng",
        "th ese", "para graph", "custom er", "tha t", "train ed", "th e",
        "finan cial", "Factor s", "suffi cient", "informe d", "A dditional", "201 5/849",
    }),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        # Chapters: "1. Compliance and reporting" (wraps onto further lines).
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        # Sections 4.1, 4.1.4 ... Title must start with a capital: a wrapped
        # line "4.32 to 4.37 of those Guidelines" is a cross-reference.
        HeadingRule(2, r"(?P<number>4\.\d+)\s+(?P<title>[A-Z].*)"),
        HeadingRule(3, r"(?P<number>4\.\d+\.\d+)\s+(?P<title>[A-Z].*)"),
    ),
    # The unnumbered sub-headings of chapters 1-3, printed on a line alone.
    literal_headings={
        "Status of these guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter and scope of application": 2,
        "Addressees": 2,
        "Definitions": 2,
        "Date of application": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3),
    title_unit_h_levels=(1, 2, 3),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
)
