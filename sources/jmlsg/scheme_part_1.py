"""How JMLSG Guidance Part I (October 2026) prints its structure: declarations only.

Region: the Preface and chapters 1-8 with their annexes, PDF pages 7-201 (the PDF has no page
numbers in its text layer; page n of the file is page n here). Not in the region, by declaration:
  pages 1-6    cover and contents (the contents also lists an "Executive summary" the PDF does not print)
  pages 202-207  Glossary of terms (a two-column term / meaning table)
  pages 208-216  Appendix I (a diagram of the UK's AML responsibilities) and Appendix II
Everything here is read by sources/jmlsg/extract.py and common/narrative.py.
"""

from common.narrative import HeadingRule, NumberingScheme
from sources.jmlsg.extract import JmlsgLayout

# Notes on Part I (pins as at the registered edition; tests assert the values).
#
# Numbering: every chapter ends where the contents page says (1.65, 3.49, 4.82, 6.99, 7.45, 8.34); chapter 5
# numbers three levels (5.1.15, 5.2.13, 5.3.293, ...). The contents page is stale for chapter 2 (it prints
# 2.16-2.21; the chapter runs to 2.24): the body wins. A bare number is a Preface paragraph, a dotted one a
# chapter's. Annexes are served as one flat unit each.
#
# What the PDF prints by position that is not body text, each served separately rather than dropped. The
# margin column holds the legal sources a paragraph rests on ("Regulation 18", "POCA ss 327-330"): served in
# margin_notes, keyed by the paragraph they stand beside (by row, nearest number); a margin row on a page
# with no number is an orphan (none in Part I). Footnotes: a lone small number at the foot, then its text;
# Word restarts the numbering and prints "22A" once, so the served key is the running order and
# footnote_numbers has the printed label and page; one note has no marker the layout shows; "*" notes are
# served in notes. One red pointer line ("See Revisions Sept 2026 Annex 5-V Pooled Accounts", p166) is
# declared by page and exact text.
#
# Heading overprint (p47): the heading "General principles - use of risk categories and factors" prints on
# top of the last line of 4.42, so poppler's lines interleave the two. The heading's words are claimed from
# the printed italic run, token by token, and read after the text line. The printed footnote rule (three
# lines of underscores) is counted.
#
# Rows: words that share a printed row are one line (a number and its text; a bullet glyph and its text).
# Two poppler lines share a row only if they sit side by side, so a heading and a text line that merely
# share a height are two rows. Chapter and annex headings are the declared number of rows at the top of a
# page, joined to one line. Bold or italic whole rows left of the text column are sub-headings (chapters
# only; annexes are flat, so their own "1." numbering is text, never read as the Preface's). The forms in
# Annexes 5-I/1 to 5-II/2 are read by row, cells joined by " | ".
#
# Lifecycle: legal_weight is industry_guidance, not hmt_approved_guidance, because the PDF never says Part I
# is HM Treasury approved (Preface 27 says only that POCA and the Terrorism Act require a court to take
# approved guidance into account), so hmt_approval is "not_stated". Two revisions are marked by the PDF
# itself as awaiting approval and recorded verbatim with their page in lifecycle.awaiting_hmt_approval:
# paragraphs 3.10 to 3.36 (p33) and a section of chapter 6 (footnote on p185). The text served is the text
# printed; the revised text of both is on JMLSG's revisions page, not in this PDF. published is 2026-10-01
# with precision "month" (the PDF prints "October 2026").
#
# Spacing and prose lines: a printed hyphen that is spaced (" - ", 29 in Part I) is declared and the gate
# requires the body's list to equal it. Six prose lines that open like a paragraph number (wrapped cross-
# references such as "5.3.92 to 5.3.125 provide...") and three cross-references inside a paragraph are
# declared, each read against the PDF. Order check: the poppler -layout order test exempts p47 (the
# overprint) and the margin and footnote words it floats; a hidden run on p151 ("Full name of Customer"
# appears twice in the text layer, poppler places it once) is the one known mismatch with pypdf.
CHAPTER_PAGES = frozenset(set(range(7, 55)) | set(range(70, 149)) | set(range(168, 202)))
# Annexes 4-I..4-III (pp 55-69) and 5-I/1..5-V (pp 149-167): read flat, no markers, no sub-headings
FLAT_PAGES = frozenset(set(range(55, 70)) | set(range(149, 168)))

LAYOUT = JmlsgLayout(
    first_page=7,
    last_page=201,
    chapter_pages=CHAPTER_PAGES,
    flat_pages=FLAT_PAGES,
    heading_rows={
        7: 1,
        12: 2, 25: 2, 31: 2, 39: 2, 70: 2, 168: 2, 187: 2, 196: 2,  # CHAPTER n + title
        55: 3, 61: 2, 68: 2,  # Annex 4-I, 4-II, 4-III
        149: 4, 151: 5, 153: 4, 155: 4, 157: 4, 159: 4,  # Annex 5-I/1 .. 5-II/2 (forms)
        161: 2, 163: 2, 166: 2,  # Annex 5-III, 5-IV, 5-V
    },
    table_pages=frozenset(range(149, 161)),
    footnote_count=30,
    cell_order_pages=frozenset({47}),  # the heading that overprints a text line (p47)
    revision_pointers={166: "See Revisions Sept 2026 Annex 5-V Pooled Accounts"},
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"CHAPTER (?P<number>(?P<n>\d)) (?P<title>[A-Z].+)", noun="Chapter", sequential=True, lines=1),
        HeadingRule(1, r"(?i:ANNEX) (?P<number>\d ?- ?[IV]+(?:/\d)?) (?P<title>[A-Z][A-Z0-9 /,&’'()\-–]+)", noun="Annex", lines=1),
    ),
    literal_headings={"PREFACE": 1},
    # "1.1", "5.3.94A" (scope "5.3"), and the preface's bare "6." (no scope, the dot required)
    paragraph=r"(?P<number>(?:(?P<scope>\d{1,2}(?:\.\d{1,2})?)\.)?(?P<n>\d{1,3})(?P<sfx>[A-Z]?))(?(scope)|\.)",
    section_noun="section",
    positional_heading_ids=True,
    title_unit_levels=(1, 2),
    title_unit_h_levels=(2,),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    # The author's own spaced dashes ("Internal controls - specific requirements"), kept as printed.
    # The body's spaced dashes are exactly these 29, each inside ONE printed line (so none is a wrap artefact).
    keep_spaced_dashes=(
        "19 - 24", "27 - 5", "5 - 5", "5 - V", "60 - 1", "FCA - should", "Protection - Subject", "appropriately - both",
        "assurance - to", "complexity - networks", "controls - specific", "correspondents - located",
        "crime - must", "differences - between", "implications - the", "investments - which", "present - such",
        "regimes - fulfilling", "relationship - through", "responsibility - for", "risk - for", "sector - is",
        "services - that", "slowly - most", "sources - where", "these - this", "these - this", "these - this",
        "verification - of",
    ),
    # Lines that open like a paragraph number but are wrapped cross-references, each read against the PDF.
    prose_line_starts=(
        "5.3.92 to 5.3.125 provide further guidance", "5.3.51 and 5.3.52, it is important",
        "5.3.139 to 5.3.142)", "5.3.192 to 5.3.198. The UK Border Agency", "5.3.8 to 5.3.16.", "8.12 and 8.18).",
    ),
    # A flat (annex) page's own numbered paragraph that is, by coincidence, the next Preface number.
    inert_marker_ok=(
        ("31. The FATF maintains two lists", "paragraph 31 of Annex 4-I, a flat page whose numbering is not read"),
    ),
    # Cross-references in the middle of a paragraph that name the paragraph which follows it.
    scan_ignore=(
        (r"\(paragraphs 5\.3\.133 to 5\.3\.138\)", "5.3.132 lists the paragraph ranges that follow it"),
        (r"\(paragraphs 5\.3\.143 to 5\.3\.176\)", "5.3.150 or 5.3.132 lists the range that follows"),
        (r"5\.3\.151", "a cross-reference inside the paragraph before 5.3.151"),
    ),
)
