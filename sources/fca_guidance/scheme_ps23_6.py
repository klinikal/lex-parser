"""How PS23/6 (Financial promotion rules for cryptoassets, June 2023) prints its structure.

A tagged InDesign policy statement in the PS26/9 template: no running head, a page number at the foot,
chapter-scoped paragraphs "1.1". Body region: Chapters 1-6, PDF pages 3-65 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-2); Annex 1, the list of non-confidential
respondents (pp 66-67); Annex 2, the abbreviations (pp 68-69); and Appendix 1, the near final rules (pp 70-93, the
legal instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figures 2 and 3 (pp 26, 39) are flow charts: their text is left out and described. Figure 1 (p12) is a table of
    # three product categories, which stays; only the label of the arrow under it is left out.
    figures=(
        Figure(
            page=12,
            caption="Figure 1: Financial promotion marketing restrictions product categories",
            area=(200.0, 555.0, 450.0, 600.0), lines=1,
            description=(
                "Three coloured columns side by side, headed Readily Realisable Securities (RRS), Restricted Mass Market "
                "Investments (RMMI) and Non-Mass Market Investments (NMMI), with a long arrow beneath them pointing right "
                "and labelled \"More restrictions\". The text of the three columns is served as a table; only the arrow's "
                "label is not."),
        ),
        Figure(
            page=26,
            caption="Figure 2: Stylised example of how firms could apply the DOFP rules",
            area=(0.0, 120.0, 595.0, 552.0), lines=22,
            description=(
                "A flow chart of seven boxes joined by downward arrows: the firm shows the consumer the financial promotion "
                "(with the appropriate risk warning and no incentives to invest); the consumer requests to view the Direct "
                "Offer Financial Promotion; the firm begins on-boarding and conducts relevant checks such as KYC/AML checks "
                "and obtains the consumer's name; the firm shows the personalised risk warning; the consumer categorises "
                "themselves as a restricted, high net worth, self-certified sophisticated or certified sophisticated investor; "
                "the firm assesses the investment as appropriate for the consumer; and the firm shows the Direct Offer "
                "Financial Promotion and the consumer is able to place their money in the investment. "
                "Beside the boxes, a box with an hourglass reads \"At least 24 hours must elapse\", next to a tall arrow with "
                "a head at each end that runs from the consumer's request down to the last box. "
                "The note under the chart about the self-certified category is served in the text."),
        ),
        Figure(
            page=39,
            caption="Figure 3: When do firms need to comply with the consumer journey rules?",
            area=(0.0, 120.0, 595.0, 520.0), lines=24,
            description=(
                "A flow chart of three yes/no questions, top to bottom: whether the consumer is an existing investor (has "
                "previously received a DOFP from the firm); whether the consumer has signed a valid investor declaration "
                "with the firm within the last 12 months; and whether the firm has assessed the specific investment as "
                "appropriate for the consumer. "
                "A No to the first leads to \"Firm must comply with all consumer journey rules\", a No to the second to \"Firm "
                "must comply with the rules on client categorisation\" and a No to the third to \"Firm must comply with the "
                "rules on the appropriateness assessment\". "
                "A Yes to each of the first two leads to the next question, and a Yes to the third leads to \"Firm can "
                "communicate DOFP to the consumer\"."),
        ),
    ),
    # figures in Tables 4 and 5 whose last digits the kerning cut off; read off the page images (pp 61, 63)
    word_repairs=frozenset({"40 0k+", "137,60 0", "151,80 0"}),
    first_page=3,
    last_page=65,
    header_patterns=(),
    has_running_head=False,
    # p26: the stylised flow chart (Figure 2) is read box by box, in poppler's block order
    
    # the tables (Table 1-6, Figure 1): read cell by cell, so a cell that wraps keeps its sentence
    cell_order_pages=(9, 10, 12, 19, 20, 21, 29, 61, 63, 64),
    # p49: in block order the 5.20 lead-in is read before the 5.18 bullets that precede it; y order puts it back
    y_order_pages=(49,),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our response"},
    # Reviewed against the PDF (3 candidates): each is two real words or a word and an acronym or a reference, not one
    # word cut by kerning.
    not_splits=frozenset({"firm ie", "CP 22/2", "similar UK", "bold/ underlined"}),
    heading_exclude=(r"Question \d+(\.\d+)?:",),
    heading_colours=frozenset({"#691547", "#8d5575"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    # a printed range of paragraph numbers, "paragraphs 3.36 - 3.46" (3.x), kept as printed
    keep_spaced_dashes=("36 - 3",),
    title_unit_levels=(1, 3, 4, 5),
)
