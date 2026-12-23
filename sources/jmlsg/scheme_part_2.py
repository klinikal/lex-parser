"""How JMLSG Guidance Part II (Sectoral guidance, June 2023, updated December 2025) prints its structure.

Region: the 22 sectors with their annexes and appendices, PDF pages 3-284 (page n of the file is page n here).
Not in the region, by declaration: pages 1-2 (cover, contents).

Each sector is its own Word document, so the layout differs between sectors (paragraph numbers at x=65, 72,
78 or 170; a margin column of legal sources only in sector 1A; page numbers printed on pages 2-57 and 93-110
only). Everything here is declared; sources/jmlsg/extract.py and common/narrative.py do the reading.
Citations are the document's own: "paragraph 1A.4" is paragraph 4 of sector 1A; an annex is "Annex 15-II".
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.jmlsg.extract import JmlsgLayout

# Notes on Part II (pins as at the registered edition; tests assert the values).
#
# The last paragraph of each sector is pinned in tests/test_part_2.py. A second reader (pdftotext -layout)
# sees every paragraph number at the start of a row that is served, and nothing served that it does not see,
# apart from one wrapped cross-reference (6.47). Annexes and appendices are one unit each, read flat ("Annex
# 15-II", "Appendix 1"); the PDF prints the third annex of sector 1 as "ANNEX I-III", served as printed.
#
# What the PDF itself gets wrong, declared here and not corrected: - It prints no 7.40, 7.50, 7A.16 or 17.32
# (skipped_numbers); no other number is skipped. - Sector 15 numbers its last three paragraphs "15.66" to
# "15.68" a second time (after 15.68). The first set is the paragraphs; the second is served as an
# unnumbered unit of the heading it sits under, with its printed numbers in the text. - Sector 16 prints
# "16. 25" and "16. 33" to "16. 39" with a space inside the number: joined, and each recorded in
# extraction.word_repairs. Raised ordinals ("3 rd", "26 th") are joined too; the PDF's own spelling of the
# page is "3rd". - 13.60 wraps onto a line that opens "13.61 - 13.67 below)": declared inert, so it is not
# read as paragraph 13.61.
#
# By position, counted in extraction.excluded: the printed page number at the foot (only some pages print
# one); the margin column of legal sources (sector 1A only: margin_pages); footnotes with their markers
# (each note's number is the first word of its printed line, so a raised marker glued to a word is never
# read as a note: note_number_opens_line); two "*" notes (pp 85 and 110, with the printed rule above the
# second). Sector, annex and appendix headings are the declared top rows of their page, read by the heading
# rules (sector titles are matched exactly, so "1. The Travel Rule..." in an annex cannot open a sector).
# Bold or italic whole rows left of the text are sub-headings; a heading wrapped over two rows is one.
# Running prose the PDF sets in italics (each sector's "Note: This sectoral guidance...") is declared in
# not_headings, and the bold cells of the risk tables and Figure 1 are not headings (no_subheading_pages).
#
# Table and figure pages: every tagged data table is read by cell (read_tagged_tables), so a page with one is
# expected to differ from pdftotext -layout, which orders the cells of a row differently. The order test knows
# those pages; page 280 is a figure, declared (cell_order_pages). Every letter on them is still checked against pypdf.
#
# Lifecycle: the cover prints "June 2023 (Updated December 2025)": published 2023-06-01, updated 2025-12-01
# (both precision "month"). The PDF never says HM Treasury approved it and marks no revision as awaiting
# approval: hmt_approval is "not_stated", awaiting_hmt_approval is empty, legal_weight is industry_guidance.
#
# Known noise, left as it is. Eight wrapped sentences are served as lower-case-titled sections (units s-123,
# s-193, s-246, s-247, s-256, s-300, s-301 and the title unit h-7: "employment related schemes, please refer
# to Sector 7 ...", and similar). They are body text printed in the heading face. Declaring them
# not_headings would remove those units and renumber the ids after them (the h-<n> ids are stable
# citations), so they stay; a consumer should not read them as sections. Four other wrapped sentences set in
# the heading face are declared not_headings.
# annexes, appendices: read flat (no markers, no sub-headings)
FLAT_PAGES = frozenset(
    set(range(11, 17)) | {26} | set(range(81, 89)) | set(range(116, 128)) | set(range(174, 192))
    | set(range(255, 259)) | set(range(278, 285))
)
CHAPTER_PAGES = frozenset(set(range(3, 285)) - FLAT_PAGES)

LAYOUT = JmlsgLayout(
    first_page=3,
    last_page=284,
    chapter_pages=CHAPTER_PAGES,
    flat_pages=FLAT_PAGES,
    heading_rows={
        # sector headings: one row
        **{p: 1 for p in (3, 17, 27, 33, 49, 58, 64, 68, 89, 93, 103, 111, 113, 128, 133, 137, 151, 158,
                          192, 202, 219, 237, 239, 259, 265)},
        # annexes and appendices: the label row and the title rows
        11: 2, 14: 3, 15: 2, 26: 2, 81: 3, 116: 4, 122: 2, 174: 2, 176: 3, 180: 2, 182: 3, 188: 2,
        255: 1, 256: 1, 258: 2, 278: 2,
    },
    footnote_count=69,
    page_number_pages=frozenset(set(range(3, 58)) | set(range(93, 111))),
    margin_pages=frozenset(range(17, 26)),
    number_pattern=r"\d{1,2}[A-Z]?\.\d{1,3}[A-Z]?\.?",
    star_zone_y=560.0,
    note_number_opens_line=True,
    typed_headings=False,
    read_tagged_tables=True,  # every tagged table, cell by cell
    cell_order_pages=frozenset({280}),  # a figure's cells poppler orders differently
    # sector 16 prints "16. 25" .. "16. 39" with a space inside the number
    spaced_numbers=("16. 25", "16. 33", "16. 34", "16. 35", "16. 36", "16. 37", "16. 38", "16. 39"),
    join_ordinals=True,
    no_subheading_pages=frozenset({94, 95, 96, 104, 105, 166}),  # risk tables and Figure 1: bold cells, not headings
    join_heading_rows=5.0,
    heading_max_words=20,
    # whole rows in italics or bold that are running prose (a sector's "Note:" and introduction), read against the PDF
    not_headings=(
        "Note: This sectoral guidance", "in conjunction with the main guidance set out in Part I of the Guidance and the frequently",
        "Where a firm also offers pension savings", "This sector does not aim to provide guidance",
        "This sectoral guidance considers specific issues", "This sectoral guidance is intended for firms such as prime brokers",
        "secondary market.", "Firms addressing the money laundering/terrorist financing risks in trade finance",
        "A firm’s business activities with such funds",
        # wrapped sentences set in the heading face (their first words begin mid-sentence): body text, never a section
        "purposes of providing institutional funds", "main guidance set out in Part I of the Guidance, and the guidance in sector 12",
        "I of the Guidance and, where relevant, the guidance in Part II Section 11", "have regard to the guidance in Sector 16",
    ),
    inert_line_starts=("13.61 – 13.67 below)",),
)

# The sector titles, as the contents page and each sector's first page print them. A sector heading is read only
# by its exact title: "1. The Travel Rule ..." (the first numbered point of an annex) must never open a sector.
SECTOR_TITLES = (
    "Retail banking", r"Money service businesses \(as customers of banks\)", "Credit cards, etc", "Electronic money",
    "Credit unions", "Wealth management", r"Financial advisers \(including financial planners\)",
    "Life assurance and life-related protection, pension and investment products", "General insurers",
    "Non-life providers of investment fund products", "Discretionary and advisory investment management",
    "Execution-only stockbrokers", "Motor finance", "Consumer credit providers", "Asset finance", "Private Equity",
    "Corporate finance", "Trade finance", "Correspondent Relationships", "Syndicated Lending", "Wholesale markets",
    "Name-passing brokers in inter-professional markets", "Brokerage services to funds", "Invoice finance",
    "Cryptoasset exchange providers and custodian wallet providers",
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>\d{1,2}A?)[:.] (?P<title>" + "|".join(SECTOR_TITLES) + ")", noun="Sector", qualify=True, lines=1),
        HeadingRule(1, r"(?i:ANNEX) (?P<number>[\dA-Z]+ ?- ?[IV]+) (?P<title>[\(A-Z].+)", noun="Annex", qualify=True, lines=1),
        HeadingRule(1, r"(?i:Annex) (?P<number>[IV]+) – (?P<title>[A-Z].+)", noun="Annex", qualify=True, lines=1),
        HeadingRule(1, r"(?i:Appendix) (?P<number>[\dA-Z]) (?P<title>[A-Z].+)", noun="Appendix", qualify=True, lines=1),
    ),
    # "1.8", "1A.4", "7A.13", "3.21." (a trailing dot in sectors 3 and 4)
    paragraph=r"(?P<number>(?P<scope>\d{1,2}[A-Z]?)\.(?P<n>\d{1,3})(?P<sfx>[A-Z]?))\.?",
    # The source prints no 7.40, 7.50, 7A.16 or 17.32 (7.39 is followed by 7.41, 7.49 by 7.51, 7A.15 by 7A.17, 17.31 by 17.33).
    skipped_numbers=("7.40", "7.50", "7A.16", "17.32"),
    # Lines that open like a paragraph number but are wrapped cross-references (each read against the PDF), and the
    # three paragraphs of sector 15 that the PDF numbers 15.66-15.68 a SECOND time (after 15.68; the first set
    # stands): served as text of the heading they sit under, with their printed numbers in the text.
    prose_line_starts=(
        "1.36 below.", "7.32 to 7.40, further reference", "3.2 above). Where such products", "1.38 of sector 1: Retail",
        "5.7. In view of the risk", "6.47 in Part I of the JMLSG", "13.64 b and c above",
        "15.42 is applicable.", "5.5 for further guidance)", "18.49 on expected activity", "20.29 below (Who is",
        "20.35 below). Additionally",
        "15.66 The firm must train staff", "15.67 Trade Finance staff", "15.68 The red flag risk factors",
    ),
    section_noun="section",
    inert_marker_ok=(
        ("13.61 – 13.67 below)", "a wrapped cross-reference inside paragraph 13.60, not paragraph 13.61"),
    ),
    # Cross-references inside a paragraph to the paragraph that follows it.
    scan_ignore=(
        (r"paragraph 8\.34 below", "8.33 refers to the next paragraph"),
        (r"\(see 11\.8 below\)", "11.7 refers to the next paragraph"),
        (r"Paragraphs 17\.7 to 17\.9", "17.6 refers to the paragraphs after it"),
        (r"13\.61 – 13\.67 below", "13.60 refers to the paragraphs that follow it"),
    ),
    positional_heading_ids=True,
    # "Investment", a label in the table of 20.29, was once read as a heading (s-305, with s-305.u54 under it)
    retired_positions=((305, "Any other investment manager"),),
    retired_unnumbered=((54, "Any other investment manager"),),
    title_unit_levels=(1, 2),
    title_unit_h_levels=(2,),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
)
