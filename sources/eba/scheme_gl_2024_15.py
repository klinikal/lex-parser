"""How EBA/GL/2024/15 (restrictive measures, PSPs and CASPs) prints its structure.

Body region: pages 28-42 of the Final Report that holds both guidelines (chapters 1-4). From page 43
on is the cost-benefit analysis and consultation feedback of this guideline.
"""

from common.narrative_pdf import PdfLayout
from sources.eba import scheme_restrictive_measures as shared

LAYOUT = PdfLayout(
    first_page=28,
    last_page=42,
    header_patterns=shared.HEADER,
    header_lines_per_page=2,
    footnote_first=1,
    footnote_count=10,
    # reviewed: footnote 4 is the last digit of "2022/25544."; "Section 4.2.2" on the same page is body text
    footnote_hints=((4, "2022/25544."),),
    wrapped_hyphens=True,
    # Kerning splits and words broken at a line end, reviewed in context against the PDF.
    word_repairs=frozenset({
        "enter s", "(whitelist-~ing).", "Parlia-~ment", "identif ied", "ame nded", "s hould", "appropriat e", "posi tive", "situ ation", "contro lled", "th em",
        "no-~tify", "other-~wise", "refer-~ence", "sta-~tus", "Com-~mission", "accompany-~ing", "man-~age",
        "fre-~quency", "designa-~tion", "oc-~cur,", "free- format", "ad-~dress", "trigger-~ing", "sys-~tems",
    }),
    not_splits=frozenset({"CASPs s"}),  # the "s" belongs to "should" on the next word
)

SCHEME = shared.scheme(5, {"Definitions": 2})
