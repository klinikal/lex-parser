"""How ESMA75-223375936-6099 (public statement on non-MiCA-compliant ARTs and EMTs, 17 January 2025) prints its structure."""

from common.narrative import HeadingRule, NumberingScheme, PointRule
from common.narrative_pdf import PdfLayout

# Notes on this document (a public statement). No numbered paragraphs and no sub-headings: doc_type
# "statement", legal_weight "non_binding", numbered_paragraphs=0, dates inferred from the cover (a statement
# has no application date). The scheme's only heading rule never matches; the printed title is a literal
# heading, so the statement is one unit with its bullets as points. The page number is read as the lowest of
# two equal digits in the furniture, because the date "17 January" holds a "1". The merge bar for guidance
# is every word, in order, so paragraph boundaries inside a section are not recovered (the block detector
# needs a numbered paragraph to read its indent from). The poppler comparison ignores a token that is only
# hyphens (the bullet glyph poppler sets apart from its line). No landing page was found by search, so the
# PDF URL stands in (ASSUMPTION in the registry).
LAYOUT = PdfLayout(
    first_page=1,
    last_page=3,
    header_patterns=(),
    positional_footnotes=True,
    footnote_first=1,
    footnote_count=5,
    furniture_lines=3,
    word_repairs=frozenset({'action s'}),
    not_splits=frozenset({'Title V', 'through EU'}),
)

SCHEME = NumberingScheme(
    noun="paragraph",
    headings=(HeadingRule(1, r"(?P<number>ZZZ)\s+(?P<title>Never)"),),
    literal_headings={
        "Public Statement\nOn the provision of certain crypto-asset services in relation\nto non-MiCA compliant ARTs and EMTs": 1,
    },
    emphasised_prose=(  # one entry per printed line
        'MiCAR of ARTs/EMTs for which they offer related services and [to] refrain, as from 30 June',
        '2024, from carrying out services that constitute offering to the public, seeking admission to',
    ),
    paragraph=r"(?P<number>(?P<n>\d+))\.\s*(?=ZZZ)",
    points=(PointRule("bullet", r"(?P<key>[●•])", "bullet"),),
)
