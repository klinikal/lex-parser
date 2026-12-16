"""How ESMA75-453128700-1263 (Supervisory Briefing: Authorisation of CASPs under MiCA, 31 January 2025) prints its structure.

Body region: pages 5-19 (cover, address page and contents before it; printed page numbers are the PDF's). Chapters 1-8
(no dot), sections "3.1" ... "8.2" (titles may wrap), one unnumbered sub-heading under 7. The text is dash bullets and
prose with no numbered paragraphs, so each section is one unit (placement inside a section is best effort; every word is
present, in order). `doc_type` is a supervisory briefing: guidance for NCAs, not binding.
"""

from common.narrative import HeadingRule, NumberingScheme
from common.narrative_pdf import PdfLayout

# Notes on this document (the shortened public version of the briefing national authorities use; doc_type
# "supervisory_briefing", legal_weight "non_binding"). Chapters 1-8 (no dot), sections 3.1 to 8.2, dash
# bullets and prose, no numbered paragraphs, so each section is one unit (same bar as the statements: every
# word, in order, correct sections; paragraph boundaries inside a section are not recovered).
#
# unprinted_footnotes=(12,): the body cites footnote 12 ("holdings12") and the PDF prints no text for it.
# The marker is removed and footnote 12 is served empty; any other missing footnote still fails, and the
# poppler script does not read that marker as the start of the footer. glyph_bullets=("o",): sub-bullets set
# as the letter o, whose place poppler does not report, are left out of both sides of the comparison but
# still served. 17 reviewed word repairs. The "Contents" link under chapter 1 is declared emphasised prose,
# not a heading. A section title that wraps keeps its second line (5.2, 5.3, 6.2, 6.3, 8.1: none of the
# continuation lines is declared prose). Chapter 7's unnumbered sub-heading "Core principles/minimum
# standards" is a literal heading, so chapter 7 serves as that one section (number empty). The contents
# check passes with one declared variant (the contents prints 6.4 as a long sentence). No landing page was
# found by search, so the PDF URL stands in.
LAYOUT = PdfLayout(
    first_page=5,
    last_page=19,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=13,
    glyph_bullets=("o",),  # sub-bullets are set as the letter o
    unprinted_footnotes=(12,),  # "holdings12": the body cites footnote 12, the PDF never prints its text
    furniture_lines=0,
    word_repairs=frozenset({'spen t', 'confli cting', 'I CT', 'T o', 'arra ngements.', 'o peration', 't he', 'CASP s', 'w here', 'and /or', 'applic ation.', 'reasonabl y', 'allow s', 'complian ce', 'e scalation'}),
    not_splits=frozenset(set()),
)

SCHEME = NumberingScheme(
    noun="section",
    headings=(
        HeadingRule(1, r"(?P<number>[1-8])\s+(?P<title>[A-Z].*)"),
        HeadingRule(2, r"(?P<number>\d\.\d)\s+(?P<title>[A-Z].*)"),
    ),
    literal_headings={'Core principles/minimum standards': 2},  # the unnumbered sub-heading under 7 (the contents lists it)
    emphasised_prose=(  # one entry per printed line
        'Contents',
    ),
    # every heading level the document prints is served as a unit, so a parent heading with no body of its own is found by its title
    title_unit_levels=(1, 2),
    title_unit_h_levels=(1, 2),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
)
