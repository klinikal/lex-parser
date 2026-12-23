"""How FG26/3 (Operational Incident Reporting, March 2026) prints its structure.

A Word export (tagged, 27 pages) in the FG24/6 template: chapter-scoped paragraphs "1.1", no running head, no
footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 27"). Body region: Chapters 1-7,
PDF pages 3-27 (printed page numbers equal PDF page numbers). Not in the region, by declaration: the cover (p1) and
the contents (p2).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figure 1 (p10) is an image with no text layer: nothing is left out of the text, the diagram is described
    figures=(
        Figure(
            page=10,
            caption="Figure 1: standard and enhanced reporting",
            description=(
                "A flow chart in two columns, each a box with an arrow down to the next. Under \"Standard reporting\" (most firms, "
                "all those not listed in 7.2) the firm reports as soon as practicable, and at least within 24 hours. Under "
                "\"Enhanced reporting\" (firms listed in 7.2) the firm submits the initial phase of its report as soon as "
                "practicable, and at least within 24 hours (see 7.4), then intermediate phase updates if relevant (see 7.9), "
                "then finalises its report, usually within 30 working days of the incident being resolved (see 7.13)."),
        ),
    ),
    first_page=3,
    last_page=27,
    # the incident-report field tables, read cell by cell (a field's long description is one cell, not spliced with its neighbours)
    cell_order_pages=(12, 13, 14, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,),
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 27"),
    block_starts=True,
    # Reviewed against the PDF (1 candidate): "Part 4A" is a part reference, not one word cut by kerning.
    not_splits=frozenset({"Part 4A", "firm/FMI o"}),  # "firm/FMI" then a table cell's "o" sub-bullet, not one word
    footnote_first=1,
    footnote_count=0,
    bold_markup=True,
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (15, False): 3},
    regular_heading_sizes=frozenset({(21, False)}),
    heading_colour_text={"#ffffff": r"Response"},
    heading_colours=frozenset({"#6f1b45"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2, 3),
    # list items of a table cell that open with a printed "- " ("- Regional: ..."), after the item's wrapped last line
    keep_spaced_dashes=("centre - Regional", "jurisdictions - Global", "relationship - Third"),
)
