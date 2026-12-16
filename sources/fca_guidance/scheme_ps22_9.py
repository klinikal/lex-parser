"""How PS22/9 (A new Consumer Duty: feedback to CP21/36 and final rules, July 2022) prints its structure.

A tagged InDesign policy statement in the FG22/5 template: a two-line running head, a page number, chapter-scoped
paragraphs "1.1", no footnotes, white-on-box "Our response" headings. Body region: Chapters 1-15, PDF pages 3-85 (printed
page numbers equal PDF page numbers). Not in the region, by declaration: the cover and contents (pp 1-2), Annex 1
(respondents, pp 86-89), Annex 2 (abbreviations, pp 90-91) and Appendix 1 (the made rules, pp 92-161).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=85,
    header_patterns=(r"A new Consumer Duty Feedback to CP21/36 and final rules",),
    block_starts=True,
    header_band=62.0,  # the head sits lower than the Approach Document's: its title line ends at y 54.7
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (17, False): 4, (18, True): 4},
    heading_colours=frozenset({"#701b45"}),
    heading_colour_text={"#ffffff": r"Our response:?"},
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    # Reviewed against the PDF (1 candidate): "feed back" is two real words ("to feed back"), not one cut by kerning.
    not_splits=frozenset({"feed back"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1,),  # a chapter that opens with a sub-heading ("2 Scope ... / Overview") still serves its title
)
