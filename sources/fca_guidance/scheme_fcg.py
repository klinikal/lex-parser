"""How the Financial Crime Guide (FCG), May 2026, prints its structure.

A Handbook sourcebook printed from the Handbook website (untagged PDF, 159
pages). Body region: chapters 1-8, PDF pages 4-137. Not in the region, by
declaration: page 1 (cover) and pages 2-3 (contents) and the Annex, pages 138-159
("Common terms": a two-column Term | Meaning table, which needs row reading
where the chapters' tables need column reading; a separate step).

Citations are the Handbook's own: "FCG 3.2.5" is paragraph 5 of section 3.2.
Numbering restarts per section (scope "3.2"); the printed marker sometimes
carries a trailing dot ("FCG 1.2.1.").
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=4,
    last_page=137,
    header_patterns=(r"FCG",),
    footer_patterns=(
        r"FCG Financial Crime Guide: A firm’s guide to countering",
        r"financial crime risks \(FCG\)",
        r"www\.handbook\.fca\.org\.uk",
        r"May 2026",
    ),
    # a chapter-title page: rows of dots, "CHAPTER", and the title repeated sideways
    decoration_patterns=(r"\.", r"CHAPTER"),
    decoration_x_min=540.0,
    # the eight chapter-title pages, and the lines removed over all of them (asserted by the gate)
    decoration_pages=(4, 12, 26, 66, 77, 88, 102, 124),
    decoration_count=48,  # 8 pages x 6 lines: four rows of dots, "CHAPTER", the title again sideways
    # the document has no footnotes: declared, so a stray superscript fails the run instead of staying in the text
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    # the sub-headings ("Governance") are bold grey at 18px; "Arial" is the bold face, "ArialMT" the regular
    bold_families=frozenset({"Arial"}),
    heading_sizes={(18, False): 3},
    heading_colours=frozenset({"#333333"}),
    marker_pattern=r"FCG \d+\.\d+\.\d+\.?",
    row_order=False,
    # Reviewed against the PDF: acronyms and a word ("crime MI", "customer ID", "Part II", "with UK"), not kerning splits.
    not_splits=frozenset({
        "crime MI", "with UK", "customer ID", "Bank AG", "Part II", "under UK", "breach UK", "monitor UK",
        "OFSI UK", "process /",
    }),
    column_headers=(r"Examples of good practice", r"Examples of poor practice"),
    repeated_box_headers=106,
    # a word a narrow box cell wraps with no hyphen (5.2.3A "authenticatio / n"), read off the page image
    word_repairs=frozenset({"authenticatio n"}),
)

SCHEME = NumberingScheme(
    noun="FCG",
    headings=(
        # "FCG 2 Financial crime systems and controls" (wraps onto a second line)
        HeadingRule(1, r"FCG (?P<number>(?P<n>\d+)) (?P<title>[A-Z].*)", noun="FCG", sequential=True),
        # "Section : FCG 2.1 Introduction"
        HeadingRule(2, r"Section : FCG (?P<number>\d+\.\d+) (?P<title>[A-Z].*)", noun="FCG"),
    ),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3),
    title_unit_h_levels=(1, 2, 3),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?:FCG\s*)?(?P<number>(?P<scope>\d+\.\d+)\.(?P<n>-?\d+)(?P<sfx>[A-Z]?))\.?",
    # The source prints no 7.1.3 (a Handbook provision deleted without a placeholder): 7.1.2 is followed by 7.1.4.
    skipped_numbers=("7.1.3",),
    # 7.2 opens with "FCG 7.2.-1" (printed before 7.2.1, outside the count)
    leading_numbers=("7.2.-1",),
    # Lines that open like a marker but are wrapped cross-references to other Handbook provisions
    # ("SYSC / 6.1.1R and SYSC 3.2.6R", "FCG 2.2.6G on staff recruitment"), each read against the PDF.
    prose_line_starts=(
        "6.1.1R and SYSC 3.2.6R", "3.2.6A – J or SYSC 6.3", "FCG 2.2.6G on staff recruitment",
        "3.2.4G.", "FCG 8.1.2G apply.",
    ),
    positional_heading_ids=True,
    closing_blocks=True,
    # the author's own spaced dash in "... 2020 - www.handbook...", kept as printed, declared and gated
    keep_spaced_dashes=("2020 - www",),
    scan_ignore=(
        (r"see FCG 8\.2\.3 for more detail",
         "a cross-reference from 8.2.2 to paragraph 8.2.3, the next paragraph, not a boundary"),
    ),
)
