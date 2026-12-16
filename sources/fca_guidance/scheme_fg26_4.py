"""How FG26/4 (Material Third Party Reporting, March 2026) prints its structure.

A Word export (tagged, 39 pages) in the FG24/6 template: chapter-scoped paragraphs "1.1", no running head, no
footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 39"). Body region: Chapters 1-7,
PDF pages 3-39 (printed page numbers equal PDF page numbers). Not in the region, by declaration: the cover (p1) and
the contents (p2).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=39,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 39"),
    block_starts=True,
    # Reviewed against the PDF (2 candidates): "SS 2/21" is the PRA's Supervisory Statement reference and "flow chart" two
    # real words, not one word cut by kerning.
    not_splits=frozenset({"SS 2/21", "flow chart"}),
    # the template tables (pp 16-35, landscape) open each row with its field id ("1.01", "3.10"): table rows, not paragraphs
    row_ids_inert=True,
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
    # printed with spaced dashes, kept as printed (table cells and bullet lead-ins)
    keep_spaced_dashes=("basis - this", "Notification - New", "FCA - Client", "FCA - Market", "person - either", "FMI - has"),
    title_unit_levels=(1, 2, 3),
    # three field ids of the template tables read exactly as the next paragraph number would ("1.05" for 1.5, "2.08" for
    # 2.8, "4.09" for 4.9): row ids, table text, each read against the PDF
    inert_marker_ok=(
        ("1.05 FRN", "field id 1.05 of the notification template (p17), a table row"),
        ("2.08 Supply Chain", "field id 2.08 of the notification template, a table row"),
        ("4.09 Outcome of", "field id 4.09 of the notification template, a table row"),
    ),
)
