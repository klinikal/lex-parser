"""How PS26/13 (Crypto Regime: Application of FCA Handbook for Regulated Cryptoasset Activities, June 2026) prints its structure.

A tagged InDesign policy statement in the PS26/11 template: no running head, a page number at the foot, chapter-scoped
paragraphs "1.1". Body region: Chapters 1-14, PDF pages 4-90 (printed page numbers equal PDF page numbers). Not in
the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of non-confidential respondents (p91);
Annex 2, the abbreviations (pp 92-95); and Appendix 1, the made rules (pp 96-252, the legal instruments with their
own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # the timeline on p72 has no caption: its labels are left out of the text and it is described
    figures=(
        Figure(
            page=72,
            anchor="have therefore published an indicative timeline in this Policy Statement",
            area=(0.0, 470.0, 595.0, 740.0), lines=41,
            description=(
                "A timeline along a horizontal line with dated markers above it: final questions published (PS26/13, June 2026), "
                "the gateway application period closing (28 February 2027) and regime go-live (25 October 2027), and a banner "
                "\"Ongoing post go-live supervisory review of regulatory return data\" over a box \"Post-implementation refinement\" "
                "(supplementary questions added, removed or amended based on supervisory need, data quality, and proportionality "
                "and firm burden). "
                "Boxes below the line read: initial supplementary questions developed, tested and iterated based on voluntary "
                "engagement with firms; a demonstration form published as an example; authorised firms to begin submitting "
                "'Baseline' and 'Existing' regulatory returns, with initial supplementary questions added to the flexible "
                "returns platform beneath; and a post implementation consultation on cryptoasset regulatory returns."),
        ),
    ),
    first_page=4,
    last_page=90,
    # the tables, read cell by cell with rows from the PDF's table tags; the question boxes (pp 13, 39, 73) and the cost table (p81) stay read by row
    cell_rows_from_tags=True,
    cell_order_stop={30: 359.0},  # the footnote under the SYSC table ("* Except for the TC Sourcebook ...", from y 361) is not a cell
    cell_order_pages=(30, 33, 38, 43, 45, 46, 47, 90,),
    header_patterns=(),
    has_running_head=False,
    
    # p65: the lone "Question 12:" box (label and text side by side) is read after the next paragraph's first lines;
    # p80: Table 1 starts the page's table, whose header "Benefits | Costs" is split from its columns in block order
    y_order_pages=(65, 80),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our [Rr]esponse:?|The Financial Ombudsman’s response"},
    heading_exclude=(r"Question \d+(\.\d+)?:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (6 candidates): each is two real words, a word and a letter or an acronym, or a
    # reference ("PRIN 2A", "Responsibility Z", "Category B", "obtain UK"), not one word cut by kerning.
    not_splits=frozenset({"PRIN 2A", "Responsibility Z", "obtain UK", "Category B", "a version", "establish UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 3, 4, 5),
)
