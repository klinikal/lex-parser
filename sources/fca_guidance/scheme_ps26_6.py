"""How PS26/6 (Senior Managers & Certification Regime Review, April 2026) prints its structure.

A tagged InDesign policy statement in the PS26/9 template (same heading sizes and colours): no running head, a page
number at the foot, chapter-scoped paragraphs "1.1". Body region: Chapters 1-3, PDF pages 4-18 (printed page numbers
equal PDF page numbers). Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of
respondents (pp 19-22); Annex 2, the abbreviations (pp 23-24); and Appendix 1, the made rules (pp 25-104, the legal
instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=18,
    header_patterns=(),
    has_running_head=False,
    block_starts=True,
    # Reviewed against the PDF (2 candidates): "with HM" (HM Treasury) and "Question G" (a consultation question's label) are two
    # real words each, not one word cut by kerning.
    not_splits=frozenset({"with HM", "Question G"}),
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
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
)
