"""How EBA/GL/2017/11 (internal governance under CRD, repealed by EBA/GL/2021/05) prints its structure.

Body region: pages 13-58 of the Final Report (chapters 1-4, paragraphs, and
Annex I). Pages 1-12 are the cover, contents, summary and background; from
page 59 on is the EBA's cost-benefit analysis and consultation feedback.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

LAYOUT = PdfLayout(
    first_page=13,
    last_page=58,
    header_patterns=(r"GUIDELINES ON INTERNAL GOVERNANCE",),
    footnote_first=4,
    footnote_count=27,  # 4-30
    # Heuristic proposals that are NOT splits: the left word is whole and the fragment begins the next.
    not_splits=frozenset({"appropriate c", "function sh", "potential c", "committee s", "institution sh", "guide th", "with EU", "under EU", "function h", "appropriate de", "the m", "audit fu"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        HeadingRule(2, r"Title (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Title"),
        HeadingRule(2, r"Annex (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Annex", restart=True, lines=3),
        HeadingRule(4, r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
        HeadingRule(3, r"(?P<number>(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
    ),
    literal_headings={
        "Status of these guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter": 2,
        "Addressees": 2,
        "Scope of application": 2,
        "Definitions": 2,
        "Date of application": 2,
        "Repeal": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
)
