"""How ESMA75-113276571-1742 (Opinion on services in relation to non-MiCA-compliant ARTs/EMTs) prints its structure.

An Opinion, not a guideline: five pages, no contents page and no tables; the body is the whole
document (pages 1-5). Printed page numbers are the PDF's. The cover title is the first four body
lines; four unnumbered bold headings ("Introduction and legal basis", "Background", "Opinion",
"Conclusion") carry paragraphs 1-28, which run straight through. Three lines inside paragraphs
12 and 21 are set in bold for emphasis: declared prose, not headings.
"""

from common.narrative import NumberingScheme
from common.narrative_pdf import PdfLayout

# Notes on this document (an Opinion, not a guideline: the registry carries doc_type "opinion" and
# legal_weight "non_binding"). Five pages, 28 numbered paragraphs under four unnumbered headings, no tables.
# The date and reference above the title are tagged furniture (furniture_lines=3, recorded and removed from
# poppler's words by text). A line ending at a hyphen before a capital ("non -" / "MiCA") is one word under
# wrapped_hyphen_rules. Remediation is "no later than three months following publication" (paragraph 27):
# there is no notification deadline, so compliance_deadline is None.
LAYOUT = PdfLayout(
    first_page=1,
    last_page=5,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=1,
    furniture_lines=3,  # the date and the reference above the title, and the address line
    # Each a kerning split of one word, read against poppler's plain reading of the same pages.
    word_repairs=frozenset({
        "a ddress", "superviso ry", "A RTs",
        # not proposed by the heuristic; found by the poppler comparison
        "acc ordance", "wh o", "functionaliti es",
    }),
    not_splits=frozenset({"Title V", "allow EU"}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(),
    title_lines=(
        "Opinion",
        "On the provision of crypto asset services in relation to non-",
        "MiCA-compliant asset -referenced tokens and e -money",
        "tokens",
    ),
    literal_headings={
        "Introduction and legal basis": 1,
        "Background": 1,
        "Opinion": 1,
        "Conclusion": 1,
    },
    emphasised_prose=(
        "to ARTs or EMTs that are not compliant with the applicable requirements",
        "trading platform, provides exchange services, executes orders, receives and",
        "transmits orders, places crypto -assets, provides advice, transfer services,",
    ),
    wrapped_hyphen_rules=True,  # "non -" at a line end before "MiCA": one word
    paragraph=r"(?P<number>(?P<n>\d+))\.",
)
