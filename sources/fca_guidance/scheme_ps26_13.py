"""How PS26/13 (Crypto Regime: Application of FCA Handbook for Regulated Cryptoasset Activities, June 2026) prints its structure.

A tagged InDesign policy statement in the PS26/11 template: no running head, a page number at the foot, chapter-scoped
paragraphs "1.1". Body region: Chapters 1-14, PDF pages 4-90 (printed page numbers equal PDF page numbers). Not in
the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of non-confidential respondents (p91);
Annex 2, the abbreviations (pp 92-95); and Appendix 1, the made rules (pp 96-252, the legal instruments with their
own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=90,
    header_patterns=(),
    has_running_head=False,
    block_order_pages=(72,),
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
