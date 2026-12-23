"""How PS26/9 (Crypto Regime: Admissions & Disclosures and Market Abuse Regime for Cryptoassets, June 2026) prints its structure.

A tagged InDesign policy statement in the PS26/11 and PS26/13 template: no running head, a page number at the foot,
chapter-scoped paragraphs "1.1". Body region: Chapters 1-4, PDF pages 6-70 (printed page numbers equal PDF page
numbers). Not in the region, by declaration: the cover and contents (pp 1-3); the Glossary, a two-column table
(pp 4-5); Annex 1, the list of non-confidential respondents (pp 71-72); Annex 2, the abbreviations (pp 73-74);
Annex 3, the compatibility statement (pp 75-80, its own paragraph numbering "1."); and Appendix 1, the made rules
(pp 81-214, the legal instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=6,
    read_tagged_tables=True,  # every tagged data table is read by cell (common.table_cells)
    last_page=70,
    header_patterns=(),
    has_running_head=False,
    # p19: in block order the 2.44 lead-in ("We proposed limited exceptions ...") is read after the bullets that follow
    # it; y order puts it back (found by the reading-order check against poppler)
    y_order_pages=(19,),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (21, True): 5, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our response"},
    heading_exclude=(r"Question \d+(\.\d+)?:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # Reviewed against the PDF (15 candidates): each is two real words, "UK" or "CP" (the acronym) after a word, not one
    # word cut by kerning.
    not_splits=frozenset({"large UK", "strengthen UK", "require UK", "where UK", "detail UK", "support UK", "expect UK",
                          "among UK", "with UK", "under UK", "Large UK", "small UK", "other UK", "most UK",
                          "individual CP"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"Chapter (?P<number>(?P<n>\d+)) (?P<title>.+)", noun="Chapter", sequential=True),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    # 3.12 wraps onto a line that begins with the paragraph reference "3.12 to clarify how ..." (prose, not a marker)
    prose_line_starts=("3.12 to clarify",),
    # 3.68 uses a spaced hyphen as a dash ("trading platforms - the group ... these proposals - was more varied"), not a wrapped word
    keep_spaced_dashes=("platforms - the", "proposals - was"),
    closing_blocks=True,
    title_unit_levels=(1, 3, 4, 5),
)
