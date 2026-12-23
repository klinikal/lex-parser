"""How PS21/3 (Building operational resilience: feedback to CP19/32 and final rules, March 2021) prints its structure.

A tagged InDesign policy statement in the FG22/5 template: a two-line running head, a page number, chapter-scoped
paragraphs "1.1", no footnotes. Body region: Chapters 1-6, PDF pages 3-47 (printed
page numbers equal PDF page numbers). Not in the region, by declaration: the cover and contents (pp 1-2), Annex 1
(respondents, pp 48-49), Annex 2 (examples of relevant existing FCA requirements, pp 50-55), Annex 3 (abbreviations, pp 56-57) and
Appendix 1 (the made rules, pp 58-76).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figure 1 (p8) is a timeline: its text is left out and described
    figures=(
        Figure(
            page=8,
            caption="Figure 1",
            area=(0.0, 565.0, 595.0, 790.0), lines=30,
            description=(
                "A timeline of three dated steps, each with a line running right to a grey box that reads that firms should "
                "ensure that they are able to operate within their impact tolerances. "
                "March 2021: PS21/3 published, and a 1 year implementation period begins for firms to operationalise the policy "
                "framework. "
                "March 2022: final rules come into force, the implementation period ends, and a 3 year transitional period begins "
                "for firms to remain within their impact tolerances as soon as reasonably practicable. "
                "March 2025: the transitional period ends."),
        ),
    ),
    first_page=3,
    last_page=47,
    header_patterns=(r"Building operational resilience: Feedback to CP19/32 and final rules",),
    block_starts=True,
    # p5: the four bullets of 1.15 sit in a box read after the "1.16" line; p38: the "Q9:" label is read after the question under it
    y_order_pages=(5, 38),
    header_band=62.0,  # the head sits lower than the Approach Document's: its title line ends at y 54.7
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (17, False): 3, (18, True): 4, (17, True): 5},
    heading_colours=frozenset({"#701b45", "#eb595e"}),
    # "Our response" is white on a box; the italic black lead-ins ("Cross-regulatory alignment") are level 5, "Figure N" is a caption
    heading_colour_text={"#ffffff": r"Our response:?", ("#000000", True): r"(?!Figure \d).+"},
    heading_exclude=(r"Q\d+:",),
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    not_splits=frozenset(),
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
    # the author's own spaced dash in "the policy - to provide firms with more flexibility" (6.x), kept as printed
    keep_spaced_dashes=("policy - to",),
    scan_ignore=(
        (r"assessed whether \(a\) the degraded service",
         "an inline (a)/(b) enumeration inside one sentence of the response to 3.11, not a list"),
    ),
    title_unit_levels=(1,),  # a chapter that opens with a sub-heading ("2 Scope ... / Overview") still serves its title
)
