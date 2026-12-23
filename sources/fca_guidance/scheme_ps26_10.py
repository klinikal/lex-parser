"""How PS26/10 (Crypto Regime: Stablecoin issuance, June 2026) prints its structure.

A tagged InDesign policy statement in the PS26/11 template: no running head, a page number at the foot,
chapter-scoped paragraphs "1.1", footnotes at the foot of a page. Body region: the unnumbered Summary and
Chapters 1-11, PDF pages 4-57 (printed page numbers equal PDF page numbers). Not in the region, by declaration:
the cover and contents (pp 1-3); Annex 1, the list of non-confidential respondents (p58); Annex 2, the
abbreviations (pp 59-60); and Appendix 1, the made rules (pp 61-158, the legal instrument).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    read_tagged_tables=True,  # every tagged data table is read by cell (common.table_cells)
    last_page=57,
    header_patterns=(),
    has_running_head=False,
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=3,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our [Rr]esponse"},
    heading_exclude=(r"Question \d+:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (11 candidates): each is a word and "UK", a reference ("CP 25/14"), or the author's own
    # spaced slash ("Know Your Customer / Anti-Money Laundering"), not one word cut by kerning.
    not_splits=frozenset({
        "different UK", "some UK", "large UK", "allow UK", "require UK", "Customer /", "where UK", "CP 25/41",
        "prohibit UK", "permit UK", "CP 25/14",
    }),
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
