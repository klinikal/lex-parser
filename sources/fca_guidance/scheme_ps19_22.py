"""How PS19/22 (Guidance on Cryptoassets: Feedback and Final Guidance to CP19/3, July 2019) prints its structure.

A tagged InDesign policy statement in the PS21/3 template: a three-line running head (a "Search" button, the FCA name and
the title), a page number, chapter-scoped paragraphs "1.1", no footnotes. Body region: Chapters 1-4 (pp 3-23), Appendix 1 (the Perimeter Guidance, pp 29-50) and
Appendix 2 (its Q&A, pp 51-54): PDF pages 3-54 (printed page numbers equal PDF page numbers). The appendices restart
paragraph numbering at "1." under their own heading (HeadingRule restart), so Appendix 1's paragraph 7 is cited
"Appendix 1, paragraph 7". Not in the region, by declaration: the cover and contents (pp 1-2), Annex 1 (the respondents,
pp 24-26) and Annex 2 (the abbreviations, pp 27-28), which sit between chapter 4 and the appendices and are declared
decoration (see the layout), and the imprint (p55).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figure 1 (p30), a flow chart: its boxes, answers and side notes are left out of the text and described instead
    figures=(
        Figure(
            page=30,
            caption="Figure 1: Do I need to be authorised by the FCA?",
            area=(0.0, 408.0, 595.0, 750.0), lines=29,
            description=(
                "A flow chart of four yes/no questions, top to bottom: carrying on activities by way of business in the "
                "United Kingdom; being involved with specified investments of any kind; carrying on a regulated activity; and "
                "whether the activities are excluded in full under the RAO. "
                "A No to the first or third question, or a Yes to the fourth, leads to \"Authorisation likely not required\"; "
                "a Yes to each of the first three leads to the next question, a No to the second also leads to the third, "
                "and the fourth question's other exit, unlabelled, leads to \"Authorisation likely required\". "
                "Side notes beside the Yes arrows read \"Consult the business order\" and \"Consult section 418 of the Act\" "
                "(first question), \"Consult part III of the RAO\" (second) and \"Consult part II of the RAO, and if an "
                "investment firm, article 4 of the RAO\" (third)."),
        ),
    ),
    first_page=3,
    last_page=54,
    header_patterns=(r"Guidance on Cryptoassets Feedback and Final Guidance to CP 19/3",),
    # Annex 1 (the respondents) and Annex 2 (the abbreviations) sit on pp 24-28, between chapter 4 and the appendices, and a
    # page range cannot skip them: every body line on those pages is declared decoration (the page's head and its page number
    # are still read as furniture, so the page counts hold) and its exact number asserted by the gate
    decoration_pages=(24, 25, 26, 27, 28),
    decoration_patterns=(r"(?!\d+$).+",),
    decoration_count=147,
    cell_order_pages=(47, 48),  # Table 1 (market participants and permissions), read cell by cell
    block_starts=True,
    # Figure 1 (a flow chart, p30) and "Cryptoasset market participants" (a box in two columns, p49): each box is read
    # whole. Read by printed row, what issuers must consider is spliced into the permissions advisers need.
    block_order_pages=(49,),
    marker_pattern=r"\d{1,2}\.",  # the appendices' "7.", which the PDF stores apart from its paragraph
    unmapped_words={"speci\ufffded": "specified", "\ufffdrm,": "firm,", "di\ufffderent": "different", "\ufffdat": "fiat"},
    header_band=62.0,  # the head sits lower than the Approach Document's: its title line ends at y 54.7
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (17, False): 3, (18, True): 4, (17, True): 5},
    heading_colours=frozenset({"#701b45", "#eb595e"}),
    # "Our response" is white on a box
    heading_colour_text={"#ffffff": r"Our response:?"},
    # the appendices' titles are read by the scheme's restart rules from their two printed lines, not by type
    heading_exclude=(r"Q\d+:", r"Appendix \d", r"Perimeter Guidance", r"Q&A"),
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    not_splits=frozenset({"Taskforce UK", "under EU", "part II", "Task Force", "Firm AB", "Firm CD", "Firm GH", "Firm AV",
                          "Firm AW", "Firm AX", "Firm AY", "Firm IJ", "Firm MN", "company OP", "Firm QR", "Firm ST",
                          "different EU", "under UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
        HeadingRule(1, r"Appendix (?P<number>\d)(?P<title>)", noun="Appendix", restart=True, lines=2),
    ),
    # a chapter's "1.1" and the appendices' own "1." (which restart under their heading)
    paragraph=r"(?P<number>(?:(?P<scope>\d{1,2})\.(?=\d))?(?P<n>\d{1,3}))\.?",
    numbered_under_restart=True,
    unnumbered_under_restart=True,
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    # Figure 1 (a flow chart, p30): "Consult section / 418 of the Act" wraps onto a line that opens with a number
    prose_line_starts=("418 of the Act",),
    title_unit_levels=(1, 2),  # a chapter that opens with a sub-heading ("2 Scope ... / Overview") still serves its title
)
