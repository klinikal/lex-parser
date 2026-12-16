"""How EBA/GL/2024/11 (Travel Rule Guidelines) prints its structure.

Body region: pages 11-33 of the Final Report (chapters 1-4, paragraphs 1-94). Pages 1-10 are the
cover, contents, summary, background and the title page of the guidelines; from page 34 on is the
EBA's cost-benefit analysis and consultation feedback.

The PDF prints two heading shapes the other EBA documents do not: section numbers with a trailing
dot ("4.1.", "4.2.1.") and, inside every section, unnumbered sub-headings ("Transfer of funds",
"Transfer of crypto-assets") that repeat. Numbered headings run 4.1-4.8 and then 4.5 again for the
direct-debit section, a printing error in the source that is kept, not corrected.
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document. Two-line running header (header_lines_per_page=2, asserted exactly).
#
# Headings: sections print a trailing dot ("4.2.1."). The unnumbered sub-headings "Transfer of funds",
# "Transfer of crypto-assets" and "Transfer of funds and crypto-assets" repeat inside every section and are
# not sections: they are in emphasised_prose and served in place as unnumbered text. title_unit_levels=(3,)
# serves 4.3, 4.5, 4.7 and 4.8, which open with a sub-section and hold no paragraph. The PDF prints "4.5."
# twice: the ninth section of chapter 4 (direct debit, paragraphs 91-94) is declared as a literal heading as
# printed and is its own unit, not a second s4.5. "4.6." runs on into the heading of its first sub-section
# and the PDF never prints "4.6.1."; kept as printed. The PDF has a contents page only for the report's four
# chapters, so the headings are declared (declared_sections in the document module, checked against poppler
# by a test).
#
# Words: footnote markers that share a digit with the text beside them are reviewed hints (footnote_hints,
# including the "<words> <n>" form for a marker that is its own word). About a hundred words wrapped at a
# hyphen (wrapped_hyphens); the ten the document's own spelling cannot decide are declared. A word wrapped
# just before a paragraph number ("para-" / "graph 37.") is joined onto the next line so the number does not
# open a body line. Roman sub-points print both "i)" and "i.".
#
# The Definitions table is served as the end of paragraph 9 in print order (term and definition are not
# separated), the same flattening as GL/2019/02.
LAYOUT = PdfLayout(
    first_page=11,
    last_page=33,
    header_patterns=(
        r"GUIDELINES ON INFORMATION REQUIREMENTS IN RELATION TO TRANSFERS\s+OF FUNDS AND",
        r"CERTAIN CRYPTO-ASSETS TRANSFERS UNDER REGULATION \(EU\) 2023/1113 \(‘TRAVEL RULE GUIDELINES’ ?\)",
    ),
    header_lines_per_page=2,
    footnote_first=1,
    footnote_count=9,
    wrapped_hyphens=True,
    # 4.6's heading runs on into its first sub-section's heading on one line ("...Regulation (EU)" / "2023/1113Risk-based procedures
    # ..."), and the PDF prints no "4.6.1." before it: cut between them, the second is served as its own (unnumbered) heading
    line_splits=(("2023/1113", "Risk-based procedures for determining whether to execute, reject"),),
    # Kerning splits, reviewed in context (the PDF prints "3 1 July 2025", "Article s", ...).
    word_repairs=frozenset({"l acking", "3 1", "Article s", "tak ing", "AML/ CFT", "asse ssment", "an other", "CA SPs", "CA SPs,",
        # words broken at a line end whose spelling the document never shows elsewhere ("x-~y" drops the hyphen)
        "inde-~pendently", "in-~itiation", "par-~ticularly", "municipal-~ity,", "Recommen-~dations",
        "oc-~casions", "ex-~tending", "ade-~quately", "ex-~ceeds", "recog-~nised",
    }),
    # "ex post" is two words
    not_splits=frozenset({"ex post"}),
    # reviewed: footnote 3 is the word after "2015/849"; "Article 3," on the same page is body text
    footnote_hints=((3, "2015/849 3"), (4, "information’4"), (9, "2015/8499")),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(
        HeadingRule(1, r"(?P<number>[1-4])\.\s+(?P<title>[A-Z].*)", noun="Chapter", qualify=True),
        HeadingRule(3, r"(?P<number>(?P<scope>\d+)\.(?P<n>\d+))\.\s+(?P<title>[A-Z].*)", noun="section"),
        HeadingRule(4, r"(?P<number>(?P<scope>\d+\.\d+)\.(?P<n>\d+))\.\s+(?P<title>[A-Z].*)", noun="section"),
    ),
    literal_headings={
        "Status of these Guidelines": 2,
        "Reporting requirements": 2,
        "Subject matter and scope of application": 2,
        "Addressees": 2,
        "Definitions": 2,
        "Date of application": 2,
        "Repeal": 2,
        # the section the PDF misnumbers: the ninth section of chapter 4 is printed "4.5." (the number
        # of the section before it). Declared as printed, so it is its own section and not a second 4.5.
        "4.5. Obligations on the payer’s PSP, payee’s PSP and IPSPs where a\ntransfer is a direct debit": 3,
        # the first sub-section of 4.6 is printed with no number, on the line 4.6's heading ends on (see line_splits)
        "Risk-based procedures for determining whether to execute, reject\nor suspend a transfer in accordance with Articles 8(1), 12, 17(1) and 21(1) of Regulation\n(EU) 2023/1113": 4,
    },
    # the unnumbered sub-headings inside every section of chapter 4 ("Transfer of funds", ...) repeat, and
    # are not sections: served as the text they are, in place
    emphasised_prose=("Transfer of funds", "Transfer of crypto-assets", "Transfer of funds and crypto-assets"),
    # a section that opens with its first sub-section (4.3, 4.5, 4.7) holds no paragraph, and is still a section
    title_unit_levels=(1, 2, 3, 4),
    title_unit_h_levels=(1, 2, 4),  # the levels whose title units are new: their ids are "h-<n>", so no body unit's id moves
    paragraph=r"(?P<number>(?P<n>\d+))\.",
    points=(
        PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
        PointRule("roman_paren", r"(?P<key>[ivx]+)\)", "roman"),
        PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
    ),
)
