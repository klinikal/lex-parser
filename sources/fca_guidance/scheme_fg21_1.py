"""How FG21/1 (Guidance for firms on the fair treatment of vulnerable customers, February 2021) prints its structure.

A tagged InDesign finalised guidance in the FG22/5 template: a three-line running head ("Search", the reference with
the publisher's name, the chapter label with the title), a page number, chapter-scoped paragraphs "1.1", no footnotes.
Body region: Chapters 1-5 and Appendices 1-2,
PDF pages 3-56 (printed page numbers equal PDF page numbers). The appendices number their paragraphs "1." again with
no chapter scope, so they are restart headings (qualified ids); their sub-headings are unnumbered. Not in the region,
by declaration: the cover and contents (pp 1-2) and the back cover (p57).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    first_page=3,
    last_page=56,
    header_patterns=(r"Search", r"FG21/1 Financial Conduct Authority"),
    header_band=70.0,
    block_starts=True,
    # the appendices' paragraph numbers ("1.") stand apart from their text by more than a cell gap
    marker_pattern=r"\d{1,2}\.",
    # pages where poppler's block order reads a box, or a heading, away from where it is printed
    y_order_pages=(21, 26, 50, 52),
    # Figure 1 (pp 4-5) is a diagram of text boxes round a cycle: read box by box, not by printed row
    block_order_pages=(4, 5),
    # Figure 1 (pp 4-5) holds whole sentences in its boxes, which are served; the four words printed round its small cycle
    # graphic and the two slanted labels of Figure 2 (p12) reach the text layer only as loose letters, so they are left out.
    # Neither diagram is reproduced: each is declared, with a description written from the page image.
    figures=(
        Figure(
            page=4,
            caption="Figure 1: summary of actions that firms should take to treat vulnerable consumers fairly",
            area=(200.0, 640.0, 360.0, 790.0), lines=15,
            description=(
                "A diagram printed across pp 4-5: six boxes, each with a heading and bullet points, joined by lines. "
                "Arrows run from Understanding customers' needs to Skills and capability, then to Product and service design, "
                "then to Customer service, and down to Communications. "
                "A line joins Communications to Monitoring and evaluation, and a line from Understanding customers' needs runs "
                "down to a small cycle graphic beside Monitoring and evaluation, with four clockwise arrows labelled Develop, "
                "Monitor, Analyse and Learn. "
                "The words in the boxes are served in the text; the four cycle labels are not."),
        ),
        Figure(
            page=12,
            caption="Figure 2 – spectrum of vulnerability",
            area=(150.0, 125.0, 520.0, 400.0), lines=20,
            description=(
                "A funnel-shaped graphic that narrows from left to right, filled with small figures of people, and ending "
                "at a point labelled Harm. "
                "An arrow along its upper edge is labelled \"More likely to have differentiated needs\" and an arrow along its "
                "lower edge is labelled \"Vulnerability/Risk of harm\"."),
        ),
    ),
    # p10 is a table of drivers of vulnerability, read cell by cell
    cell_order_pages=(10,),
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(30, False): 1, (21, False): 2, (20, False): 3, (18, False): 4},
    heading_colours=frozenset({"#eb595e", "#701b45"}),
    # Reviewed against the PDF (6 candidates): each is two real words or a word and an acronym, not one word cut by kerning.
    not_splits=frozenset({"market /", "develop MI", "a broad", "web chat", "monitor MI", "collect MI"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
        HeadingRule(1, r"Appendix (?P<number>\d)\s*(?P<title>.*)", noun="Appendix", restart=True, qualify=True, lines=3),
    ),
    # chapters: "1.1"; the appendices number "1." again, with no chapter scope (a bare number needs its full stop)
    paragraph=r"(?P<number>(?:(?P<scope>\d{1,2})\.)?(?P<n>\d{1,3}))(?(scope)\.?|\.)",
    qualify_unnumbered=True,
    points=(
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1,),
)
