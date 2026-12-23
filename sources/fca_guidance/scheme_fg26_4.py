"""How FG26/4 (Material Third Party Reporting, March 2026, updated 11 December 2026) prints its structure.

A Word export (tagged, 41 pages) in the FG24/6 template: chapter-scoped paragraphs "1.1", no running head, no
footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 41"). Body region: Chapters 1-7,
PDF pages 3-41 (printed page numbers equal PDF page numbers). Not in the region, by declaration: the cover (p1) and
the contents and version control table (p2).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figures 1 and 2 (pp 11, 14) are flow charts held as images. The December 2026 file adds a machine-read text layer
    # over each ("SUP 15.19.?R", "..--------m-------1"), which is not the FCA's wording: it is left out, and each is described
    figures=(
        Figure(
            page=11,
            caption="Figure 1: submitting notifications",
            area=(0.0, 160.0, 595.0, 595.0), lines=28,
            description=(
                "A flow chart of three yes/no questions, each with cross-references, that decides whether a firm has to "
                "submit a notification."),
        ),
        Figure(
            page=14,
            caption="Figure 2: when to include a third party arrangement in the register",
            area=(0.0, 100.0, 595.0, 400.0), lines=22,
            description=(
                "A flow chart of two yes/no questions, each with cross-references, that decides whether an arrangement goes "
                "in the register."),
        ),
    ),
    first_page=3,
    last_page=41,
    # the reporting-template tables, read cell by cell
    cell_order_pages=(16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38,),
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 41"),
    block_starts=True,
    # Reviewed against the PDF (2 candidates): "SS 2/21" is the PRA's Supervisory Statement reference and "flow chart" two
    # real words, not one word cut by kerning.
    not_splits=frozenset({"SS 2/21", "flow chart"}),
    # a word a narrow cell wraps with no hyphen (p20, p36), read off the page image
    word_repairs=frozenset({"product/servi ce", "Substitutabili ty"}),
    # the template tables (pp 16-37, landscape) open each row with its field id ("1.01", "3.10"): table rows, not paragraphs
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
    keep_spaced_dashes=("basis - this", "Notification - New", "Tolerance - PRA", "Tolerance - PRA", "Tolerance - PRA", "Tolerance - FCA",
                      "Tolerance - FCA", "person - either", "FMI - has", "contract - typically", "person - either", "FMI - has",
                      "off - or", "future - the", "reviewed - or", "future - the", "approved - or", "future - in"),
    title_unit_levels=(1, 2, 3),
    # three field ids of the template tables read exactly as the next paragraph number would ("1.05" for 1.5, "2.08" for
    # 2.8, "4.09" for 4.9): row ids, table text, each read against the PDF
    inert_marker_ok=(
        ("1.05 | FRN", "field id 1.05 of the notification template (p17), a table row"),
        ("2.08 | Supply Chain", "field id 2.08 of the notification template, a table row"),
        ("4.09 | Outcome of", "field id 4.09 of the notification template, a table row"),
    ),
)
