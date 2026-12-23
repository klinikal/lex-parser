"""How GC26/9 (Cyber risk and resilience management, guidance consultation, November 2026) prints its structure.

A Word export (tagged, 63 pages) in the GC26/7 template, a joint FCA / PRA / Bank of England consultation: chapter-scoped
paragraphs "1.1", no running head, footnotes, a footer "Financial Conduct Authority" / "Page N of 63". Body region:
Annex 1, the draft non-Handbook guidance / supervisory statement (chapters 1-8), PDF pages 26-54. Not in the region, by
declaration: the consultation paper itself (pp 1-25: chapters 1-5, the questions and how to respond), whose chapters
are numbered 1.1 again, and Annex 2 (pp 55-63), tables listing existing requirements and sources.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=26,
    last_page=54,
    header_patterns=(),
    has_running_head=False,
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 63"),
    block_starts=True,
    footnote_first=9,
    footnote_count=31,
    footnote_marker_punct=True,
    not_splits=frozenset({"consider UK"}),  # reviewed against the PDF (1 candidate): a word and "UK", not one word cut by kerning
    bold_markup=True,
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3},
    regular_heading_sizes=frozenset({(21, False)}),
    # bold 15pt black is not a heading in this document: it is emphasis and link text (the sentence in each chapter's
    # outcomes box that maps it to the NCSC CAF's principles), so it has no level
    heading_colours=frozenset({"#007ead", "#000000"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True, lines=1),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    # "Objective A - Managing security risks" (3.1, 4.1): the NCSC CAF's own spaced dash, kept as printed
    keep_spaced_dashes=("A - Managing", "A - Managing"),
    title_unit_levels=(1, 2, 3),
    title_lines=("Draft non-Handbook guidance /", "Supervisory Statement: Cyber risk and", "resilience management"),
)
