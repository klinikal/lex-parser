"""How PS26/2 (Operational Incident and Third Party Reporting, March 2026) prints its structure.

A tagged InDesign policy statement in the PS26/9 template (same heading sizes and colours): no running head, a page
number at the foot, chapter-scoped paragraphs "1.1". Body region: Chapters 1-5, PDF pages 4-35 (printed page numbers
equal PDF page numbers). Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of
respondents (pp 36-38); Annex 2, the incident reporting templates (p39); Annex 3, the third party templates (p40);
Annex 4, the abbreviations (p41); and Appendix 1, the made rules (pp 42-71, the legal instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=35,
    # Tables 1 and 2, read cell by cell with rows from the PDF's table tags (a label centred beside a taller comment is one row)
    cell_rows_from_tags=True,
    cell_order_pages=(9, 21,),
    header_patterns=(),
    has_running_head=False,
    block_starts=True,
    # Reviewed against the PDF (2 candidates): "Part 4A" is a part reference and "except UK" is two real words ("UK
    # RIEs"), not one word cut by kerning.
    not_splits=frozenset({"Part 4A", "except UK"}),
    footnote_first=1,
    # Table 1 (p9) sets its ticks in a symbol font that poppler reads as "4", "O" and "7": digit-sized glyphs, not
    # footnote markers, so the "no stray footnote-sized number" assertion (footnote_count=0) cannot hold there. The
    # paper has no footnote block (the PDF's tag tree has no FCA_Footnote; asserted in tests/test_ps26_2.py).
    footnote_count=None,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
    # p16 prints "Our response:" with a colon
    heading_colour_text={"#ffffff": r"Our response:?"},
    heading_exclude=(r"Question \d+(\.\d+)?:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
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
    # a Chapter 3 unit cites "FG26/4 3.12 - 3.20", paragraphs of another document: a reference, not a boundary
    scan_ignore=(
        (r"FG26/4 3\.12 \u2013 3\.20",
         "a reference to paragraphs 3.12-3.20 of FG26/4, in running text"),
    ),
)
