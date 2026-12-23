"""How FG26/10 (Non-Handbook guidance on CRYPTOPRU 7: Overall risk assessment for CRYPTOPRU firms, September 2026)
prints its structure.

A Word export (tagged, 28 pages) in the FCA's finalised-guidance dress: chapter-scoped paragraphs "1.1", no running
head, no footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 28") and the marking
"FCA Official" at the top of every page after the first. Body region: Chapters 1-6, PDF pages 1-19 (printed page
numbers equal PDF page numbers). The cover shares page 1 with chapter 1, so it is declared as decoration.
Not in the region, by declaration: pages 20-28 (the feedback statement on the consultation, GC26/5, and its list
of respondents) and the cover block.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # the two charts of section 3 (p11) have no caption. The first prints its axis and legend in the text layer, which is left
    # out; the second is an image. Both are described.
    figures=(
        Figure(
            page=11,
            anchor="The diagram below illustrates how the OFR is determined for firms on each of the 3 distinct bases.",
            area=(0.0, 55.0, 595.0, 235.0), lines=16,
            description=(
                "A bar chart with a vertical axis from 0 to 900, showing for each of Issuer 1, Issuer 2 and Issuer 3 three "
                "bars, labelled PMR, FOR and KFR in the legend, and a dashed horizontal line across each issuer's group of "
                "bars. No values are printed apart from the axis scale."),
        ),
        Figure(
            page=11,
            anchor="diagram below showing the different bases for the OFTR.",
            description=(
                "A second bar chart, an image with no text layer, with a vertical axis from 0 to 1800 and, for each of "
                "Issuer 1, Issuer 2 and Issuer 3, three bars labelled in the legend OFR, \"Overall Risk Assessment - Ongoing "
                "work activities\" and \"Overall Risk Assessment - Wind-Down\", with a dashed horizontal line across each "
                "issuer's group of bars. No values are printed apart from the axis scale."),
        ),
    ),
    first_page=1,
    last_page=19,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 28"),
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    decoration_patterns=(
        r"Finalised Guidance",
        r"Non-Handbook guidance on CRYPTOPRU",
        r"7: Overall risk assessment for",
        r"CRYPTOPRU firms",
        r"FG 26/10",
        r"September 2026",
        r"FCA Official",
    ),
    decoration_pages=tuple(range(1, 20)),
    decoration_count=24,
    # the chart on p11 and the carrying-amount table over pp15-16 read cell by cell in poppler's block order (a row read
    # splits a row label of two lines from its figures)
    # pp 6-7 are nested bullet lists ("o" sub-bullets), not tables: read in poppler's order, not by row
    block_order_pages=(6, 7, 15, 16),
    bold_markup=True,
    # chapters 4-6 print their paragraph numbers with a full stop ("4.3."), which the default margin marker lacks
    marker_pattern=r"\d{1,2}\.\d{1,3}\.",
    heading_sizes={(30, False): 1, (42, False): 1, (17, False): 2},
    # (21, False) has no level here: declared because every Word-export layout declares the dress's regular heading size
    regular_heading_sizes=frozenset({(17, False), (21, False)}),
    heading_colours=frozenset({"#6f1b45"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-6])\.?\s+(?P<title>[A-Z].*)", noun="Chapter"),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))\.?",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2),
)
