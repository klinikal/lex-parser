"""How the FCA's Regulatory Priorities: Payments report (March 2026) prints its structure.

A designed 14-page report (tagged): a cover (p1), a contents page (p2), the report proper on pp 3-13 (Foreword to
Timeline) and a back cover (p14). No numbered paragraphs and no footnotes. A two-line running head ("Financial Conduct
Authority" / "Regulatory Priorities: Payments") and a bold page number at the foot of every body page. Headings are
set in colour: page titles at 45 (a regular face; "Foreword" is white on a purple band), the "What we expect firms to
do" and "What we'll do this year" boxes at 27, the executive summary's four priorities at 21. A page that opens a
priority carries a kicker "Our priorities:" at 23 above its title; the two are one heading line here.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=3,
    last_page=13,
    header_patterns=(r"Financial Conduct Authority", r"Regulatory Priorities: Payments"),
    has_running_head=True,
    block_starts=True,
    blank_line_blocks=True,
    bullet_blocks=True,
    # a signatory's job title is one unit with the name above it
    block_join_after=(r"[A-Z][a-z]+ [A-Z][a-z]+",),
    footnote_first=1,
    footnote_count=0,
    heading_sizes={(45, False): 1, (23, False): 1, (27, False): 2, (21, False): 3},
    regular_heading_sizes=frozenset({(45, False), (23, False), (27, False)}),
    heading_colours=frozenset({"#701b45"}),
    # Reviewed against the PDF (1 candidate): "Task Force" is two words (the Transatlantic Taskforce is printed one word elsewhere)
    not_splits=frozenset({"Task Force"}),
    heading_colour_text={"#ffffff": r"Foreword"},
    # the two foreword signatures are set in the 23pt purple face of the kicker "Our priorities:"; a name is two capitalised words
    heading_exclude=(r"[A-Z][a-z]+ [A-Z][a-z]+",),
    # the statistic boxes (pp 6, 8, 10) sit beside the text in a coloured panel: read each box whole, after the text
    block_order_pages=(6, 8),
    panel_x_min={6: 400.0, 8: 400.0, 10: 100.0},
    # the pull quote at the foot of p5 repeats a sentence of the text above it, set in the 27pt heading face: five lines
    decoration_pages=(5,),
    decoration_x_min=70.0,
    decoration_x_max=300.0,
    decoration_count=5,
)

SCHEME = NumberingScheme(
    noun="paragraph",
    # a report with no numbered headings or paragraphs: the rules below never match
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    # every list item is its own unit (a list after a heading has no paragraph to hold points): its glyph is its marker
    prose_line_starts=("• ", "– "),
    positional_heading_ids=True,
    closing_blocks=True,
    title_unit_levels=(1, 2, 3),
)
