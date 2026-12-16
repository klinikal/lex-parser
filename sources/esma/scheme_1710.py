"""How ESMA75-113276571-1710 (Public Statement: ESMA calls on unauthorised crypto-asset service providers to wind down orderly, while also safeguarding clients’ interests, as MiCA transitional period ends, 2026-06-23) prints its structure.

A statement of 2 pages with no numbered paragraphs: the printed title is the one heading, the text under it
is read as one unit per section (placement inside a section is best effort; every word is present, in order).
"""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document (a public statement). No numbered paragraphs; one sub-heading ("Warning for
# consumers"). doc_type "statement", legal_weight "non_binding", numbered_paragraphs=0, dates inferred from
# the cover. The printed title (or its first line) is a literal heading and the scheme's heading rule never
# matches. Paragraph boundaries inside a section are not recovered (every word, in order, is the bar). The
# poppler comparison ignores a token that is only hyphens (the bullet glyph). Landing page found and returns
# 200.
LAYOUT = PdfLayout(
    first_page=1,
    last_page=2,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=3,
    furniture_lines=3,
    word_repairs=frozenset({'acti vity', 'C ustody', 'al so'}),
    not_splits=frozenset({'solicit EU'}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    literal_headings={
        'Public Statement': 1,
        'Warning for consumers': 2,
    },
    emphasised_prose=(  # one entry per printed line
        'ESMA calls on unauthorised crypto-asset service providers',
        'to wind down orderly , while also safeguarding clients’',
        'interests, as MiCA transitional period ends',
        'ESMA is issuing this statement to clarify expectations for how unauthorised crypto-',
        'asset service providers (CASPs) must wind down activities while also protecting',
        'investors after the end of the transitional period under the Markets in Crypto -Assets',
        'Regulation (MiCA) on 1 July 2026.',
    ),
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    points=(
        PointRule("bullet", r"(?P<key>[●•])", "bullet"),
    ),
)
