"""How EBA/GL/2019/04 (ICT and security risk management), consolidated 19 May 2026, prints its structure.

The EBA's own consolidation of the 2019 guidelines as amended by EBA/GL/2025/02: six pages. Almost
everything the 2019 text said is "[deleted]" (DORA took it over); what stays are the compliance
chapter, scope, and section 3.8 (payment service user relationship management, paragraphs 92-98).
The printed numbers of the retained paragraphs are kept, so the numbering jumps from 9 to 92: declared.
"""

from common.narrative import HeadingRule, NumberingScheme
from common.narrative_pdf import PdfLayout

# Notes on this document. The bullet-glyph mark lines (\uf0da) are matched as such.
# amendment_marker_count=16 and amendment_orphan_ends=1 are declared and gated: the "O" at the top of page 2
# closes a span opened on the cover, and any other unmatched end fails.
#
# The consolidation keeps the printed numbers of retained paragraphs, so numbering runs 1-9 then 92-98: a
# declared jump (NumberingScheme.jumps); any other jump fails. "[deleted]" sections are served as unnumbered
# paragraphs reading "[deleted]" with the 2025/02 Amendment record, so a reader sees that the text was
# removed. The consolidation's own "A1" and "O" marks are never footnote markers (the digit in "A1" is not
# footnote 1). The EBA's amending report is not ingested as its own document.
LAYOUT = PdfLayout(
    first_page=2,
    last_page=6,
    header_patterns=(r"CONSOLIDATED VERSION OF GUIDELINES ON ICT AND SECURITY RISK MANAGEMENT",),
    footnote_first=1,
    footnote_count=1,
    word_repairs=frozenset({"no tification"}),
    # the EBA's consolidation marks text changed by EBA/GL/2025/02: "A1" before it, "O" (original) after
    amendment_regions=((r"\uf0daA1", r"\uf0daO", "EBA/GL/2025/02"),),
    amendment_marker_count=16,  # A1 x13, O x3 over pages 2-6
    amendment_orphan_ends=1,  # the O at the top of page 2 closes a span opened on the cover (page 1)
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(2, r"(?P<number>3\.\d)\.\s+(?P<title>[A-Z].*)", lines=1),
    ),
    literal_headings={
        "Compliance and reporting obligations": 1,
        "Subject matter, scope and definitions": 1,
        "Implementation": 1,
        "Guidelines on ICT and security risk": (1, 2),
        "Status of these guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter": 2,
        "Scope of application": 2,
        "Addressees": 2,
        "Definitions": 2,
        "Date of application": 2,
        "Repeal": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    jumps=((9, 92),),
)
