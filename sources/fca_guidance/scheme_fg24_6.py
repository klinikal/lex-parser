"""How FG24/6 (Guidance for firms that enables a risk-based approach to payments, 22 November 2024) prints its structure.

A Word export (tagged, 17 pages) in the FCA's finalised-guidance dress: chapter-scoped paragraphs "1.1",
no running head, no footnotes, a footer line on every page ("Financial Conduct Authority" and "Page N of 17").
Body region: Chapters 1-3, PDF pages 1-17 (printed page numbers equal PDF page numbers). The cover shares
page 1 with chapter 1, so it is declared as decoration, by exact line and by count (5 lines).
Not in the region, by declaration: that cover block (the document type, title, reference and date).
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.fca_guidance.extract import FcaLayout

LAYOUT = FcaLayout(
    first_page=1,
    last_page=17,
    header_patterns=(),
    has_running_head=False,
    # the footer: two lines at y=810 on every page, each matched once per page (the gate also reads the
    # number: the page's furniture must say "Page N of 17" for page N)
    footer_patterns=(r"Financial Conduct Authority", r"Page \d+ of 17"),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=0,
    # the cover block at the top of page 1, line by line: the five lines, removed and counted
    decoration_patterns=(
        r"Finalised Guidance",
        r"Guidance for firms that enables a risk-",
        r"based approach to payments",
        r"FG24/6",
        r"22 November 2024",
    ),
    decoration_pages=(1,),
    decoration_count=5,
    # Word subsets the bold face under the regular face's family name ("BCDFEE+Verdana-Bold" reads as "Verdana"
    # to pdftohtml), so bold is read from its <b> markup
    bold_markup=True,
    # chapter titles at 30/42px; the sub-headings ("Deciding when to delay a payment", "OUTBOUND PAYMENTS") at
    # 21; "Feedback" and "Applicability (Regulation 85)" at 18; the white "Response" label on its coloured band
    # at 15. The "[The following provisions will be added after paragraph 8.273 ...]" placement notes (17px,
    # purple, regular) are NOT headings: they are text, served as the first unnumbered paragraph under the
    # regulation they belong to, which is the title the reader cites.
    heading_sizes={(30, False): 1, (42, False): 1, (21, False): 2, (18, False): 3, (15, False): 3},
    # the 21px section titles ("Deciding when to delay a payment", "OUTBOUND PAYMENTS") are set in the
    # regular weight, in the heading colour, over an underline
    regular_heading_sizes=frozenset({(21, False)}),
    heading_colour_text={"#ffffff": r"Response"},
    heading_colours=frozenset({"#6f1b45"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
        # The consultation questions are boxes: a bold label ("Q2:") and the question beside it. Q2, Q4, Q6, Q7, Q8 and
        # Q10 follow a response paragraph with no heading of their own, so their text was served on the end of
        # 2.12, 2.19, 2.28, 2.32, 2.34 and 2.38: words under the wrong number, which no count or gate check sees.
        # A rule, not a list: "Q" and the next number, then the question, which is the heading's text (its lines
        # are absorbed up to the next heading), so the question is its own unit. Sequential, so each must be the
        # next number; `expected` declares there are ten, recorded in the output and asserted by the gate.
        HeadingRule(3, r"(?P<number>Q(?P<n>\d+)):\s*(?P<title>.*)", noun="Question", sequential=True, expected=10),
    ),
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    positional_heading_ids=True,
    closing_blocks=True,
    # chapters AND the level-2 titles are served: "OUTBOUND PAYMENTS" / "INBOUND PAYMENTS" head no paragraph of
    # their own and are the only place that says which way a regulation's guidance runs
    title_unit_levels=(1, 2, 3),
    # a cross-reference wrapped so that its second line opens like a paragraph number, read against the
    # PDF (3.21: "... Approach Document (see paragraphs / 6.45 to 6.50)")
    prose_line_starts=("6.45 to 6.50). A PSP can request",),
)
