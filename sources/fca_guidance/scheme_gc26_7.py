"""How GC26/7 (Decentralised Finance, guidance consultation, October 2026) prints its structure.

A Word export (tagged, 24 pages) in the FG26/3 template: chapter-scoped paragraphs "1.1", no running head, no
footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 24"). Body region: the draft
guidance (Annex 1, chapters 1-4) and Annex 2, PDF pages 4-23. The annex numbers are list numbers the PDF
does not print as text, so the two annexes are served by their titles. Not in the region, by declaration: the consultation front matter (pp 1-3),
which numbers its paragraphs "1.1" again, and the glossary (p24).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=23,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 24"),
    # the two risk tables (pp 9-10, 17-18): read cell by cell, so a cell's bullets keep their sentences
    cell_order_pages=(9, 10, 17, 18),
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    bold_markup=True,
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (15, False): 4},
    regular_heading_sizes=frozenset({(21, False), (30, False)}),
    heading_colours=frozenset({"#007ead", "#000000"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2, 3, 4),
)
