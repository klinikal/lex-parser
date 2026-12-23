"""How FG17/6 (the Approach Document) prints its structure — declarations only.

Body region: the Preface and chapters 1-20, PDF pages 3-277 (printed page
numbers equal PDF page numbers). Not in the region, by declaration:
  pages 1-2   cover, version control, contents
  pages 278-291  Annexes 1-5 (links, contacts, sample statements, merchant
                 acquiring, payment-process diagram), the Glossary of Terms and
                 the Abbreviations: forms, diagrams and two-column tables whose
                 structure this adapter does not model
Everything here is read by sources/fca_guidance/extract.py and
common/narrative.py; there is no FG17/6-specific parsing code.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from sources.fca_guidance.extract import FcaLayout, Figure

# Notes on FG17/6 (figures as at the registered edition; tests pin the exact values). Footnotes: 36,
# declared in the layout and equal to the PDF's own FCA_Footnote tags; each marker is found exactly once in
# the body and the notes are served in a top-level footnotes map. Headings are counted against the PDF's tag
# tree (FCA_Heading_1 161, _PART 18, _2 238). A lone chapter number is joined to its title; bold "Q1:"
# labels and black bold emphasis are not headings.
#
# Tables: 27 pages are re-read by row (extraction.table_pages), and the PDF tags 42 tables across the whole
# document. Cell order is approximate: rows are re-read top to bottom, but a cell that wraps over several
# lines interleaves with its neighbours. Every word is present; the pairing is not guaranteed. Read cell
# values with the PDF open. Figure 1 (p164) is a vector flow chart whose labels are outlined paths that
# neither engine can read; only its title is served (its alt text is "Chart showing the Overview of 'own
# funds'"). It is declared in `figures`, as are the close-links diagram (p31, whose 45 lines of labels are left out
# of the text) and Figures 2-4 (pp 165-167, whose box text is served): each is flagged "not reproduced" and described.
#
# Spacing: 27 kerning splits were reviewed into word_repairs, all real two-word phrases. Neither check can
# see a split that poppler itself makes in a word the document never prints joined.
#
# Marker scan: the gate's in-text marker scan is on for every unit. Seven marker-shaped spans in the served
# text are excused in scan_ignore, each as an exact span with a written reason ("section 4.1 of the EBA
# Guidelines", range cross-references, chart cells). Five inert lines that are exactly the next list marker
# (chart cells on pp 165-167) are declared in inert_marker_ok; any other inert line that is the next
# marker fails. 9 wrapped cross-references and figure labels are declared prose in prose_line_starts, each
# read against the PDF.
#
# Not modelled (also in the registry's not_modelled): cover, version control and contents (pp 1-2); Annexes
# 1-5 (pp 278-285); Glossary of Terms and Abbreviations (pp 286-291); the drawings of the diagrams on pp 31 and
# 164-167 (declared in `figures`). The source's own typos are
# served as printed (17.174 begins "CA-RTS"): the FCA bars modifying its documents.
#
# Title units: FG17/6 declared no title_unit_levels until 2026-11-22, so its chapter and part titles were
# only in extraction.headings. It now declares every level it prints; positional ids (s-<ordinal>) are
# numbered over body units only and the title units take h-<n> ids, so no id moved.
LAYOUT = FcaLayout(
    # Figures 1-4 (pp 164-167) are flow charts of own funds. Figure 1 is drawn as outlines and has no text layer. Figures 2-4
    # print lists of capital items with their CRR references in boxes that read top to bottom in the order of the arrows: that
    # text is served, and the boxes and arrows are declared as not reproduced.
    figures=(
        Figure(
            page=31,
            anchor="The following diagram sets out the types of relationships between firms and individuals",
            area=(0.0, 460.0, 595.0, 665.0), lines=45,
            description=(
                "A diagram of six arrows, lettered (a) to (f), between an applicant firm and other firms, with the firms that "
                "are close links shaded red and the applicant firm unshaded. "
                "Firm A (Parent) has an arrow (a) to the applicant firm and an arrow (d) to Firm B (Subsidiary); the applicant firm "
                "has an arrow (b) to Firm D (Subsidiary), which Firm C (Parent) also has an arrow (c) to. "
                "Firm E (Controller of the applicant firm) has an arrow (e), marked 20% or more, to the applicant firm, which has "
                "an arrow (f), marked 20% or more, to Firm F. "
                "Each arrow has a printed note, such as \"Firm A is the parent of the applicant firm\"."),
        ),
        Figure(
            page=164,
            caption="Figure 1 – Overview of ‘own funds’",
            description=(
                "A flow chart of three boxes, CET1 capital (see Figure 2) and AT1 capital (see Figure 3) shaded as Tier 1 capital, "
                "and T2 capital (see Figure 4) shaded as Tier 2 capital. "
                "Each has an arrow down to a box: \"Allowable CET1 capital: 100%\", \"Allowable AT1 capital: 33⅓% of CET1\" and "
                "\"Allowable T2 capital: 33⅓% of T1\". "
                "Lines from these three boxes join and lead to a box \"Own Funds\"."),
        ),
        Figure(
            page=165,
            caption="Figure 2 – Common Equity Tier 1 (CET1) capital",
            description=(
                "A flow chart of five boxes joined by downward arrows: CET1 items, prudential filters, CET1 deductions, CET1 "
                "temporary waiver and CET1 capital. "
                "The words in the boxes, with their lettered items and CRR references, are served in the paragraph under the "
                "caption; the boxes and arrows are not."),
        ),
        Figure(
            page=166,
            caption="Figure 3 – Additional Tier 1 capital",
            description=(
                "A flow chart of four boxes joined by downward arrows: AT1 items, AT1 deductions, AT1 temporary waiver and AT1 "
                "capital. "
                "The words in the boxes, with their lettered items and CRR references, are served in the paragraph under the "
                "caption; the boxes and arrows are not."),
        ),
        Figure(
            page=167,
            caption="Figure 4 – Tier 2 capital",
            description=(
                "A flow chart of four boxes joined by downward arrows: T2 items, T2 deductions, T2 temporary waiver and T2 capital. "
                "The words in the boxes, with their lettered items and CRR references, are served in the paragraph under the "
                "caption; the boxes and arrows are not."),
        ),
    ),
    first_page=3,
    last_page=277,
    # the tagged tables, read cell by cell with their rows taken from the PDF's own table tags (a first-column cell of several paragraphs is one row); the untagged ones (pp 241, 248, 250) stay read by row
    cell_rows_from_tags=True,
    cell_order_pages=(17, 19, 20, 21, 28, 32, 47, 54, 78, 79, 80, 81, 82, 98, 100, 103, 104, 116, 117, 143, 155, 158, 239,),
    # The running head is two lines, the title and a label ("Preface", "Chapter 7", "Annex 1": the
    # label names what the NEXT page range is, and p277 already says "Annex 1"). The head is removed by
    # position; only the title is declared, and every page must carry it.
    header_patterns=(
        r"The FCA’s role under the Payment Services Regulations 2017 and the Electronic Money Regulations 2011",
    ),
    # p101 and p240 are two-column tables whose label cells ("Charges and interest", "Relevant EBA Guideline(s)") are
    # read by poppler away from their rows: position order puts each label beside its text
    y_order_pages=(101, 240),
    # closing paragraphs after a bullet list: recorded (and counted as closing_blocks), read by the scheme
    block_starts=True,
    footnote_first=1,
    footnote_count=36,
    # pdftohtml's size in px (11.3 pt body = 17), italic?  ->  level
    heading_sizes={(30, False): 1, (21, False): 2, (18, False): 3, (17, False): 4, (17, True): 5},
    heading_colours=frozenset({"#701b45", "#eb595e"}),
    # "Figure 1 – Overview of ‘own funds’" is set in black bold, like emphasis
    heading_colour_text={"#000000": r"Figure \d+ – .*"},
    heading_exclude=(r"Q\d+:",),
    # Reviewed against the PDF (27 candidates the vocabulary heuristic proposed): each is two real
    # words or an acronym and a word ("Part II", "small PI", "web page", "of ten days"), not one
    # word cut by kerning. A candidate not listed here fails the run until it is reviewed.
    not_splits=frozenset({
        "Part 4A", "Exit SI", "before IP", "Annex 6G", "Part II", "term PI", "small PI", "a PI", "Part IV",
        "authorised/ registered", "Before IP", "full UK", "with IP", "of ten", "other UK", "Method B", "Method C",
        "methods B", "method D", "Method D", "web page", "REG DATA", "with UK", "provide HM", "Annex 1R", "with HM",
        "which go",
    }),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        # "1 Introduction", "10 Safeguarding": the chapter number and title
        # are joined by the extractor. Sequential, so only the next chapter number reads.
        HeadingRule(1, r"(?P<number>(?P<n>\d{1,2}))\s+(?P<title>[A-Z].*)", noun="Chapter", sequential=True),
    ),
    # "4.67": the chapter number scopes the numbering, which restarts per chapter.
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2, 3, 4, 5),
    title_unit_h_levels=(1, 2, 3, 4, 5),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<scope>\d{1,2})\.(?P<n>\d{1,3}))",
    points=(
        PointRule("alpha_paren", r"\((?P<key>[a-z])\)", "alpha"),
        PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
    section_noun="section",
    positional_heading_ids=True,
    closing_blocks=True,
    # The author's own spaced dashes ("Chapter 19 - Financial crime"), kept as printed; the tidy rule that joins
    # a word wrapped at its hyphen ("sub - contractors") would otherwise close them. Declared, and the gate
    # requires the body's spaced dashes to be exactly this list.
    keep_spaced_dashes=("19 - Financial", "19 - Financial", "11 - Complaints", "July - 31"),  # one entry per occurrence
    # Lines that open like a marker but are running prose, each read by a
    # person against the PDF: wrapped cross-references ("see paragraphs / 3.69 – 3.72"),
    # and a figure label.
    prose_line_starts=(
        "3.69 – 3.72)", "3.112 ‘Assessing fitness and propriety’", "(c) or (d) of the EMRs (as applied by",
        "8.143 for further details", "1.2 is modified to take account", "1.6 for other complaints",
        "6.5 – 6.5D, which sets out", "(b) (see Chapter 20", "17.60 on certificates",
    ),
    # Marker-shaped tokens inside served text that are not boundaries, each
    # excused as exactly the span that holds it, each read against the PDF.
    # The in-text scan stays on for everything else (paragraphs, points, trailing_text).
    # Inert lines that are exactly the next list marker, declared table/figure text.
    inert_marker_ok=(
        ("(a) Capital instruments (e.g. ordinary shares)", "first cell of the own-funds chart, Figure 2 (p165)"),
        ("(a) Securitised assets", "prudential-filters cell of Figure 2 (p165)"),
        ("(a) Losses for the current financial year", "deductions cell of Figure 2 (p165)"),
        ("(a) Own AT1 instruments", "deductions cell of Figure 3 (p166)"),
        ("(a) Own T2 instruments", "deductions cell of Figure 4 (p167)"),
    ),
    scan_ignore=(
        (r"section 4\.1 of the EBA Guidelines",
         "cites the EBA Guidelines' own section 4.1, not a paragraph of this chapter"),
        (r"paragraphs 1 \(a\) to \(e\) of Part 1",
         "a range in a cross-reference to Schedule 1 of the PSRs"),
        (r"\] \([a-z]\) ",
         "a row of the own-funds charts (Figures 2-4: '[CRR 26, 27] (a) Capital instruments'): table cells, not a list"),
        (r"submit to us: \(a\) a notification",
         "an enumeration run inline within one printed line, not a list"),
        (r"conditions \(a\) and \(d\) of SCA-RTS Article 33",
         "a cross-reference to conditions (a) and (d) of the SCA-RTS"),
    ),
)
