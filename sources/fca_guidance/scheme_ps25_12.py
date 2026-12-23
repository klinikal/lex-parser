"""How PS25/12 (Changes to the safeguarding regime for payments and e-money firms, August 2025) prints its structure.

A tagged InDesign policy statement in the CP26/38 template: no running head, a page number, chapter-scoped
paragraphs "1.1". Body region: Chapters 1-10, PDF pages 4-48 (printed page numbers equal PDF page numbers).
Not in the region, by declaration: the cover and contents (pp 1-3); Annex 1, the list of respondents
(p49); Annex 2, the cost benefit methodology (pp 50-56, numbered "1." again under the annex with
sub-headings, which the splitter's restart headings refuse); Annex 3, the abbreviations table (pp 57-58);
and Appendix 1, the made rules (pp 59-176, the legal instrument with its own numbering).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    read_tagged_tables=True,
    first_page=4,
    last_page=48,
    header_patterns=(),
    has_running_head=False,
    # p36: the lone "Question 12:" box (label and text side by side) is read after the next paragraph's first lines
    y_order_pages=(36,),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    bold_families=frozenset({"Effra"}),
    # "Our response" is white bold 18px on a coloured box: a level-5 heading, so the FCA's answer to each
    # round of feedback is its own unit and not the tail of the last feedback paragraph
    heading_sizes={(27, False): 1, (33, False): 1, (24, False): 3, (21, False): 4, (18, False): 5},
    heading_colour_text={"#ffffff": r"Our response"},
    # "Question 3:" is a bold label in the text, not a heading
    heading_exclude=(r"Question \d+:",),
    heading_colours=frozenset({"#701b45", "#945374"}),
    # reviewed against the PDF: a word and an acronym ("support UK"), not a kerning split
    not_splits=frozenset({"support UK"}),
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
    title_unit_h_levels=(3, 4, 5),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    # A compound wrapped at its hyphen before a capital ("Post-\nRepeal Regime") joins with no space, as it
    # is one word; the author's own spaced dashes are kept exactly as printed, declared here and gated
    # (the body's spaced dashes must be exactly this list). Read against the PDF.
    wrapped_hyphen_rules=True,
    keep_spaced_dashes=("Money - Our", "firms - multi", "Regime - central"),
)
