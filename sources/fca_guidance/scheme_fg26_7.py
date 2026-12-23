"""How FG26/7 (Approach to International Cryptoasset Firms (AICF), 30 June 2026) prints its structure.

A Word export (tagged, 11 pages) in the FCA's finalised-guidance dress, the same as FG24/6: chapter-scoped
paragraphs "1.1", no running head, no footnotes, a footer line on every page ("Financial Conduct Authority" and
"Page N of 11"). Body region: Chapters 1-9, PDF pages 1-18 (printed page numbers equal PDF page numbers). The cover
shares page 1 with chapter 1, so it is declared as decoration, by exact line and by count (5 lines).
Not in the region, by declaration: that cover block (the document type, title, reference and date).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout, Figure

LAYOUT = FcaLayout(
    # Figure 1 (p9) is an image with no text layer, its caption inside the image: nothing is left out, it is described
    figures=(
        Figure(
            page=9,
            caption="Figure 1 – CATP serving UK customers through branch model",
            anchor="Figure 1 shows one potential example of a legal entity structure",
            description=(
                "A box chart: an overseas parent company at the top is joined by lines to an overseas trading platform company on "
                "the left, which is joined to a UK Branch, and to a UK subsidiary on the right. "
                "The UK Branch and the UK subsidiary sit in a shaded band that the key labels UK physical presence. "
                "Beneath the branch, text says it handles the core matching and execution activities of a trading platform to "
                "facilitate access to international liquidity; beneath the subsidiary, that it handles various other activities "
                "such as safeguarding. "
                "A key distinguishes legal entity, branch and UK physical presence."),
        ),
    ),
    first_page=1,
    last_page=11,
    header_patterns=(),
    has_running_head=False,
    # the footer: two lines on every page, each matched once per page (the gate also reads the number)
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 11"),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    # the cover block at the top of page 1, line by line: the five lines, removed and counted
    decoration_patterns=(
        r"Finalised Guidance",
        r"Approach to International Cryptoasset",
        r"Firms \(AICF\)",
        r"FG26/7",
        r"Published: 30 June 2026",
    ),
    decoration_pages=(1,),
    decoration_count=5,
    # Word subsets the bold face under the regular face's family name, so bold is read from its <b> markup
    # the glossary table on p2 has only two rows, too few for the row read; poppler's block order reads it cell by cell
    # ("UK legal entity", then its definition), which is the reading wanted, so the page is declared as read whole
    block_order_pages=(2,),
    bold_markup=True,
    # chapter number at 42 and title at 30; section titles at 21; sub-sections at 18; the 17px "Duty Rules and
    # Guidance" / "Cryptoasset Guidance" labels that head each part of a chapter
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (17, False): 4},
    regular_heading_sizes=frozenset({(21, False), (18, False), (17, False)}),
    heading_colours=frozenset({"#6f1b45"}),
    # Reviewed against the PDF (3 candidates). "L egislation" is the table header "Legislation ref." cut by kerning on
    # pp 3-4 (the same header reads whole on p4's second table); "Part 4A" and "with UK" are two real words each.
    word_repairs=frozenset({"L egislation"}),
    not_splits=frozenset({"Part 4A", "with UK"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        # chapter 2 "Glossary" is followed by a table, not a numbered paragraph: without an exact line count the heading
        # would absorb the table. Chapters 4, 6 and 7 print their title over two lines, the others over one.
        HeadingRule(1, r"(?P<number>[467])\s+(?P<title>[A-Z].*)", noun="Chapter", lines=2,
                    expected=3),
        HeadingRule(1, r"(?P<number>[1-358-9])\s+(?P<title>[A-Z].*)", noun="Chapter", lines=1,
                    expected=6),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    # the author's dashes, printed with spaces ("Schedule 6 FSMA - supplemented"); each is kept, not joined as a wrapped word
    keep_spaced_dashes=("FSMA - supplemented", "buffers - to", "authorisation - why"),
    closing_blocks=True,
    title_unit_levels=(1, 2, 3, 4),
)
