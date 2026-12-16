"""The shared structure of the two guidelines the EBA published in one Final Report on restrictive
measures (EBA/GL/2024/14 for all institutions, EBA/GL/2024/15 for PSPs and CASPs).

Chapters 1-3 number their paragraphs 1-8; chapter 4 starts again at 1, so chapter 4 is a restart
heading and the numbered sections inside it ("4.1", "4.1.1") sit under it. A two-line running header,
footnote numbers that continue across the whole report, and "a." / "(i)" / "i." lists plus the
"▪" bullet that pypdf keeps in this PDF.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule

HEADER = (
    r"GUIDELINES ON INTERNAL POLICIES, PROCEDURES AND CONTROLS TO ENSURE THE IMPLEMENTATION OF UNION AND NATIONAL RE-",
    r"STRICTIVE MEASURES",
)

# Kerning splits and words broken at a line end, reviewed in context against the PDF.
WORD_REPAIRS = frozenset({
    "accord ance", "re fer", "managem ent", "di rected", "com pliance", "fr amework", "para graph", "me asures",
    "effect ive", "compli ance", "restrict ive", "instituti on", "economi c", "pos itive", "measu res",
    "no-~tify", "refer-~ence", "sta-~tus", "ap-~propriateness", "out-~sourced,", "vulnera-~bilities,",
    "newspa-~pers", "con-~sider", "cli-~ent", "ac-~tion",
})


def scheme(chapter_4_lines: int, literals: dict) -> NumberingScheme:
    return NumberingScheme(
        noun="paragraph",
        headings=(
            HeadingRule(1, r"(?P<number>4)\.\s+(?P<title>Guidelines on internal policies.*)", noun="Chapter",
                        restart=True, lines=chapter_4_lines),
            HeadingRule(1, r"(?P<number>(?P<n>[1-3]))\.\s+(?P<title>[A-Z].*)", sequential=True, lines=1),
            HeadingRule(4, r"(?P<number>4\.\d+\.\d+\.\d+)\s+(?P<title>[A-Z].*)", noun="section"),
            HeadingRule(3, r"(?P<number>4\.\d+\.\d+)\s+(?P<title>[A-Z].*)", noun="section"),
            HeadingRule(2, r"(?P<number>4\.\d+)\s+(?P<title>[A-Z].*)", noun="section"),
        ),
        literal_headings={
            "Status of these guidelines": 2,
            "Reporting requirements": 2,
            "Subject matter and scope of application": 2,
            "Addressees": 2,
            "Date of application": 2,
            "General provisions": 2,
            **literals,
        },
        paragraph=r"(?P<number>(?P<n>\d+))\.",
        numbered_under_restart=True,
        # a section that opens with its first sub-section (4.1.3, 2024/15's 4.2 and 4.3) holds no paragraph of its
        # own and is still a section: it is served, so its printed title is a unit and not only a heading
        title_unit_levels=(1, 2, 3, 4),
        title_unit_h_levels=(1, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
        qualify_unnumbered=True,
        points=(
            # 2024/15 paragraph 17(a): "a." and "b." printed under an "a." item
            PointRule("alpha_dot_nested", r"(?P<key>[a-z])\.", "alpha", nested_in="alpha_dot"),
            PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
            PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),  # paragraph 23(e): a) to d), each with i. ii. iii.
            PointRule("roman_paren", r"\((?P<key>[ivx]+)\)", "roman"),
            PointRule("roman_close", r"(?P<key>[ivx]+)\)", "roman"),  # "i) ... v)" lists
            PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
            PointRule("bullet", r"(?P<key>▪)", "bullet"),
        ),
    )
