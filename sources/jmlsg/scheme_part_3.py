"""How JMLSG Guidance Part III (Specialist guidance, June 2020) prints its structure.

Region: PDF pages 2-79 (page n of the file is page n here): the front page of the Part (its HM Treasury approval
statement and contents) and sections 1, 3, 4 and 5 with their annexes. Section 2 is printed as a deleted
placeholder in the contents only. Not in the region, by declaration: page 1 (the cover).

Every page prints its number at the foot. Section 5 has a margin column of legal sources (pp 72-79). The annexes
(1-I, 3-I, 3-II, 4-I to 4-IV) are read flat: 3-II reproduces directive extracts as two-column tables.
Citations are the document's own: "paragraph 1.19", "paragraph 4.117", "Annex 3-II".
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.jmlsg.extract import JmlsgLayout

# Notes on Part III (pins as at the registered edition; tests assert the values).
#
# Section 3's "3.1" to "3.4" are numbered headings, served as paragraphs whose text opens with the heading.
# The PDF numbers two paragraphs of section 5 "5.51" ("5.51. An offence may be committed ..." and "5.51 No
# offence is committed ..."); the second stays in the text of the first with its printed number. Annex 3-II
# reproduces directive extracts as two-column tables: pdftotext -layout orders the cells of six of its pages
# (21, 34, 36, 40-42) differently from a row-by-row reading (cell_order_pages); every letter on them is
# still checked against pypdf. Section 5's margin column of legal sources is on pp 72-79; every page prints
# its number at the foot.
#
# The PDF has no outline and its contents page carries no page numbers, so scripts/ingest_guidance.py
# reports the sections check NOT PROVED; tests/test_part_3.py compares the parsed sections with the contents
# page instead.
#
# Lifecycle: status is in_force, with lifecycle.under_review recording that JMLSG's current-guidance page
# lists it as "under review". The front page (p 2) and section 3 (p 17) state the HM Treasury position and
# the output quotes them verbatim in lifecycle.hmt_approval_statements: the guidance is issued where there
# is no legal requirement of approval, and "Section 3 ... does not carry the same Ministerial approval as
# the other guidance in this Part, and in Parts I and II". So hmt_approval is "stated_with_exclusions",
# hmt_approval_excludes is ["Section 3: Equivalent markets"], and legal_weight stays industry_guidance. That
# sentence also says Parts I and II carry Ministerial approval, but their own PDFs do not say so, so they
# stay "not_stated".
FLAT_PAGES = frozenset({15, 16} | set(range(21, 45)) | set(range(63, 72)))
CHAPTER_PAGES = frozenset(set(range(2, 80)) - FLAT_PAGES)

LAYOUT = JmlsgLayout(
    first_page=2,
    last_page=79,
    cell_read_pages=frozenset({21,31,32,33,34,36,37,38,39,40,41,42,43}),  # the tagged tables, cell by cell
    chapter_pages=CHAPTER_PAGES,
    flat_pages=FLAT_PAGES,
    heading_rows={
        2: 1, 3: 1, 17: 1, 45: 1, 72: 1,  # the Part's front page and sections 1, 3, 4, 5
        15: 2, 21: 2, 23: 3, 63: 2, 66: 2, 69: 2, 71: 2,  # annexes 1-I, 3-I, 3-II, 4-I, 4-II, 4-III, 4-IV
    },
    footnote_count=7,
    page_number_pages=frozenset(range(2, 80)),
    page_number_x=250.0,  # centred at the foot
    margin_pages=frozenset(range(72, 80)),
    margin_x_max=183.0,  # the numbers start at x=185 (232 on p79)
    margin_right=228.0,
    note_number_opens_line=True,
    typed_headings=False,
    join_heading_rows=5.0,
    prose_runs_on=True,
    heading_max_words=20,
    cell_order_pages=frozenset({21, 31, 32, 33, 34, 36, 37, 38, 39, 40, 41, 42, 43}),  # directive extracts set as two-column tables (annex 3-I, 3-II), read by cell (tests/test_cell_read.py)
    # whole rows in italics or bold that are running prose or a contents line, read against the PDF
    not_headings=(
        "3.* Equivalent markets", "This material is issued to assist firms", "The material discusses markets",
        "The international and UK legislative frameworks", "If you are unsure about your obligations",
        "This guidance should be read alongside",
    ),
)

SECTION_TITLES = (
    r"Transparency in electronic payments \(Wire transfers\)", "Equivalent markets",
    "Compliance with the UK financial sanctions regime", "Directions under the Counter-Terrorism Act 2008, Schedule 7",
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"PART (?P<number>III): (?P<title>SPECIALIST GUIDANCE)", noun="Part", qualify=True, lines=1),
        HeadingRule(1, r"(?P<number>[1-5]): (?P<title>" + "|".join(SECTION_TITLES) + ")", noun="Section", qualify=True, lines=1),
        HeadingRule(1, r"(?i:ANNEX) (?P<number>\d-[IV]+) (?P<title>[A-Z].+)", noun="Annex", qualify=True, lines=1),
    ),
    # "1.19", "4.117", "5.2"
    paragraph=r"(?P<number>(?P<scope>\d)\.(?P<n>\d{1,3}))\.?",
    # Lines that open like a paragraph number but are a wrapped cross-reference ("see paragraph\n4.18 on ...") or, at 5.51,
    # a SECOND paragraph the PDF numbers 5.51 (the first is "5.51. An offence may be committed ..."): its text stays with
    # 5.51, printed number and all.
    prose_line_starts=("4.18 on the UK", "5.51 No offence is committed"),
    scan_ignore=(
        (r"section 3\.2 and Annex 3-II", "3.1 refers to the subsection after it"),
        (r"5\.51 No offence is committed", "the PDF numbers this paragraph 5.51 a second time"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    title_unit_levels=(1, 2),
    title_unit_h_levels=(2,),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
)
