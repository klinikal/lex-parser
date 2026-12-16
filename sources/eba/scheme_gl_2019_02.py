"""How EBA/GL/2019/02 (outsourcing arrangements) prints its structure.

Body region: pages 17-55 of the Final Report (chapters 1-4, paragraphs 1-119).
Pages 1-16 are the cover, contents, executive summary and background; from
page 56 on is the EBA's cost-benefit analysis and consultation feedback,
commentary on the guidelines rather than the guidelines.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

LAYOUT = PdfLayout(
    first_page=17,
    last_page=55,
    header_patterns=(r"FINAL REPORT ON THE GUIDELINES ON OUTSOURCING",),
    footnote_first=19,
    footnote_count=40,  # 19-58
    # Each pair is a kerning split of one word (this PDF has dozens), reviewed
    # against poppler's reading of the same pages (scripts/diff_guidance_vs_poppler.py).
    word_repairs=frozenset({
        "Conv ention", "a n", "a rrangement", "acti ons.", "action s", "action s,", "ad ditional",
        "arrangement s", "arrangement s.", "authorit ies", "c ompetent", "car ds,", "cr itical",
        "dela y.", "do es", "effect s", "function s", "function s,", "ha ve", "i nstitutions",
        "i nstitutions,", "import ance", "inf ormation", "informat ion", "infrastructure s",
        "ins titutions", "inst itutions", "institu tions,", "institut ion’s", "institution s",
        "k ey", "member s", "mon itor", "n ot", "o f", "o r", "o utsourcing", "organisationa l",
        "outsourci ng", "oversig ht", "p ayment", "p rovider", "part ies.", "pay ment", "payme nt",
        "perfo rmed", "provid er’s", "provider s", "rapi dly", "rela ted", "result s", "risk s",
        "risk s,", "s hould", "s mall", "s uch", "se rvice", "suffic iently", "super visory",
        "t he", "t o", "tak ing", "th e", "tha n", "the ir", "the se", "thei r", "there of,",
        "w hether", "st and-alone", "the se+rvice", "institut ions",
    }),
    # Heuristic proposals that are NOT splits: the left word is whole and the
    # fragment belongs to the next word ("institutions s hould").
    not_splits=frozenset({
        "establish w", "institutions s", "assign th", "service p", "obligation o",
        "institutions ha", "as k",
    }),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        # "Title I – Proportionality: ..." (wraps onto a second line)
        HeadingRule(2, r"Title (?P<number>[IV]+)\s+[–-]\s+(?P<title>.+)", noun="Title"),
        # "12.1 Supervisory conditions ...": numbered within its parent section
        HeadingRule(4, r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))\s+(?P<title>[A-Z].*)", sequential=True),
        # "12 Pre-outsourcing analysis": a bare number, 1-15 straight through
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
        "Transitional provisions": 2,
        "Repeal": 2,
    },
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 3, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
)
